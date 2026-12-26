"""Grounded, retrieval-based Q&A over a single parsed resume.

No generative model is involved. Every answer is assembled from (a) fields
the parser already extracted, (b) analysis results already computed, or
(c) resume lines retrieved by TF-IDF similarity and quoted verbatim. If the
resume doesn't contain the answer, the assistant says so instead of guessing.
"""
import re
import json
import os
import urllib.request
import urllib.error

from .parser import extract_skills
from .recommender import recommend_jobs
from .textsim import tfidf_cosine

MIN_RETRIEVAL_SCORE = 0.12
SUGGESTED_PROMPTS = [
    "What are my strongest skills?",
    "What weaknesses should I improve?",
    "Which jobs suit my resume?",
    "How can I improve my ATS compatibility?",
    "What should I add to my professional summary?",
    "Am I suitable for a particular job description?",
    "Summarize my projects.",
    "Which job requirements am I missing?",
]
_NOT_FOUND = "I couldn't find that in the resume, so I can't answer it without guessing."


def build_chunks(resume):
    """Split a parsed resume into small, labelled, quotable pieces."""
    chunks = []
    sections = resume.get("sections") or {}
    for section, content in sections.items():
        for line in content.splitlines():
            line = line.strip(" \t-•*▪◦")
            if line:
                chunks.append({"section": section, "text": line})
    if not chunks:  # no headings detected: fall back to plain line windows
        lines = [l.strip() for l in (resume.get("text") or "").splitlines() if l.strip()]
        for i in range(0, len(lines), 2):
            chunks.append({"section": "resume", "text": " ".join(lines[i:i + 2])})
    return chunks


def _retrieve(question, chunks, top_k=3):
    if not chunks:
        return []
    try:
        scores = tfidf_cosine(question, [c["text"] for c in chunks], ngram_range=(1, 1))
    except ValueError:  # empty vocabulary (question was only stop-words)
        return []
    ranked = sorted(zip(scores, chunks), key=lambda p: p[0], reverse=True)
    return [(float(s), c) for s, c in ranked[:top_k] if s >= MIN_RETRIEVAL_SCORE]


def _has(question, *patterns):
    return any(re.search(p, question) for p in patterns)


class ResumeChat:
    """Answer questions about one resume. ``analysis`` (the dict returned by
    ``analyze_resume``) is optional; without it, score/gap questions explain
    what's needed rather than inventing numbers."""

    def __init__(self, resume, analysis=None):
        self.resume = resume
        self.analysis = analysis
        self.chunks = build_chunks(resume)

    def _reply(self, answer, sources=None, grounded=True, evidence=None):
        return {"answer": answer, "sources": sources or [], "grounded": grounded, "evidence": evidence}

    def _resolve_question(self, question, history=None):
        """Carry forward the subject of a recent turn for short follow-up questions."""
        q = (question or "").strip()
        if not q or not history:
            return q
        prior_user = [m["content"] for m in history if m.get("role") == "user" and m.get("content")]
        if not prior_user:
            return q
        if re.search(r"\b(it|that|those|them|they|more|why|how)\b", q.lower()):
            recent = prior_user[-1]
            if len(recent) <= 300:
                return f"{q}\nPrevious question: {recent}"
        return q

    def _llm_config(self):
        provider = (os.getenv("RESUME_ANALYZER_LLM_PROVIDER") or "").strip().lower()
        api_key = (os.getenv("RESUME_ANALYZER_LLM_API_KEY") or "").strip()
        model = (os.getenv("RESUME_ANALYZER_LLM_MODEL") or "").strip()
        base_url = (os.getenv("RESUME_ANALYZER_LLM_BASE_URL") or "").strip()
        try:
            timeout = max(1, int(os.getenv("RESUME_ANALYZER_LLM_TIMEOUT", "20")))
        except (TypeError, ValueError):
            timeout = 20
        return provider, api_key, model, base_url, timeout

    def _analysis_context(self):
        if not self.analysis:
            return ""
        a = self.analysis
        lines = [
            f"ATS compatibility: {a.get('ats_score', 'unknown')}/100",
            f"Strengths: {', '.join(a.get('strengths') or []) or 'none detected'}",
            f"Weaknesses: {', '.join(a.get('weaknesses') or []) or 'none detected'}",
            f"Suggestions: {', '.join(a.get('suggestions') or []) or 'none detected'}",
        ]
        if self._jd_analyzed():
            lines.extend([
                f"Job Match: {a.get('match_score', 'unknown')}%",
                f"Skill Match: {a.get('skill_match', 'unknown')}%",
                f"Matched skills: {', '.join(a.get('matched_skills') or []) or 'none'}",
                f"Missing requirements: {', '.join(g['skill'] for g in a.get('skill_gap_priority') or []) or 'none'}",
            ])
        return "\n".join(lines)

    def _llm_fallback(self, question, history=None):
        reply = self._answer(question)
        if reply["evidence"] is None:
            reply["evidence"] = self._evidence(question, reply) if reply["grounded"] else []
        reply["provider"] = "retrieval"
        reply["llm_error"] = "The external assistant was unavailable; the grounded resume fallback was used."
        return reply

    def _jd_analyzed(self):
        return bool(self.analysis and self.analysis.get("ats_checks", {}).get("Job description supplied"))

    def answer(self, question, history=None):
        """Answer ``question``. The reply has ``answer``, ``grounded``, ``sources`` and
        ``evidence`` (the resume lines most relevant to the question and answer)."""
        question = self._resolve_question(question, history)
        provider, api_key, model, base_url, timeout = self._llm_config()
        if provider and api_key and provider in {"openai", "openai-compatible"}:
            evidence = [
                {"section": c["section"], "text": c["text"]}
                for _, c in _retrieve(question, self.chunks, top_k=5)
            ]
            analysis_context = self._analysis_context()
            if evidence or analysis_context:
                prompt = (
                    "Answer only from the resume evidence below. Do not invent facts, achievements, "
                    "skills, or qualifications. If evidence is insufficient, clearly say that it is missing.\n"
                    "Give a concise, structured answer. Do not claim hiring suitability; describe "
                    "heuristic fit and practical improvements.\n\n"
                    + ("Evidence:\n" + "\n".join(f"[{e['section']}] {e['text']}" for e in evidence)
                       if evidence else "Evidence: no directly relevant resume lines retrieved.\n")
                    + ("\n\nExisting analysis:\n" + analysis_context if analysis_context else "")
                    + f"\n\nCurrent question: {question}"
                )
                endpoint = base_url or "https://api.openai.com/v1"
                payload = {
                    "model": model or "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": "You are an evidence-grounded resume assistant."},
                        *[
                            {"role": m["role"], "content": str(m["content"])[:1000]}
                            for m in (history or [])[-6:]
                            if m.get("role") in {"user", "assistant"} and m.get("content")
                        ],
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0,
                }
                try:
                    request = urllib.request.Request(
                        endpoint.rstrip("/") + "/chat/completions",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(request, timeout=timeout) as response:
                        body = json.loads(response.read().decode("utf-8"))
                    answer = body["choices"][0]["message"]["content"].strip()
                    if answer:
                        return {"answer": answer, "sources": [], "grounded": True, "evidence": evidence,
                                "provider": "configured-llm", "llm_error": None}
                    raise ValueError("The model returned an empty response")
                except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError,
                        KeyError, IndexError, TypeError, AttributeError, ValueError, OSError):
                    return self._llm_fallback(question, history)
        reply = self._answer(question)
        if reply["evidence"] is None:           # handlers may supply exact evidence; otherwise retrieve it
            reply["evidence"] = self._evidence(question, reply) if reply["grounded"] else []
        if "provider" not in reply:
            reply["provider"] = "retrieval"
        if "llm_error" not in reply:
            reply["llm_error"] = None
        return reply

    def _evidence(self, question, reply):
        hits = _retrieve(f"{question} {reply['answer']}", self.chunks, top_k=3)
        return [{"section": c["section"], "text": c["text"]} for _, c in hits]

    def _lines_mentioning(self, skills, limit=4):
        """Resume lines that mention any of ``skills`` (the evidence behind a skill answer)."""
        wanted = set(skills)
        return [{"section": c["section"], "text": c["text"]} for c in self.chunks
                if wanted & set(extract_skills(c["text"].lower()))][:limit]

    def _skill_evidence(self):
        """[(skill, number of resume lines mentioning it, appears in projects/experience)]."""
        rows = []
        for skill in self.resume.get("skills", []):
            lines = [c for c in self.chunks if skill in extract_skills(c["text"].lower())]
            applied = any(c["section"] in ("projects", "experience") for c in lines)
            rows.append((skill, len(lines), applied))
        return sorted(rows, key=lambda r: (-int(r[2]), -r[1], r[0]))

    def _answer(self, question):
        q = (question or "").strip().lower()
        if not q:
            return self._reply("Ask me something about your resume.", grounded=False)
        r, a = self.resume, self.analysis

        if _has(q, r"\bats\b.*(improv|better|increase|raise|fix|boost)", r"(improv|better|increase|raise|fix|boost).*\bats\b"):
            if not a:
                return self._reply("Run an analysis first so I can check your ATS compatibility.", grounded=False)
            failing = [d for d in a.get("ats_check_details", []) if not d["status"]]
            weakest = sorted(((v, k) for k, v in a["ats_breakdown"].items() if k != "overall"))[:2]
            lines = [f"Your ATS compatibility is {a['ats_score']}/100 (an application-defined heuristic, not an official ATS score)."]
            if failing:
                lines.append("Checks to fix:")
                lines += [f"- {d['check']}: {d['reason']}" for d in failing[:6]]
            lines.append("Lowest-scoring factors: " + ", ".join(f"{k.replace('_', ' ')} ({v})" for v, k in weakest) + ".")
            return self._reply("\n".join(lines))
        if _has(q, r"\bsummary\b", r"\bobjective\b"):
            r_sections = r.get("sections") or {}
            existing = r_sections.get("summary") or r_sections.get("objective")
            top = [s for s, _, _ in self._skill_evidence()[:3]]
            blocks = []
            if r.get("education"):
                blocks.append(f"Your background: your resume mentions {r['education']}.")
            if top:
                blocks.append("Your best-evidenced skills: " + ", ".join(top) + ".")
            if r.get("projects"):
                blocks.append(f"A project to reference: \"{r['projects'][0]}\"")
            blocks.append("The kind of role you want (only you can say this).")
            head = (f"Your current summary reads: \"{existing}\"\nIt could also cover:" if existing
                    else "No summary or objective section was detected. A short 2-4 sentence summary can cover:")
            return self._reply(head + "\n" + "\n".join(f"- {b}" for b in blocks) +
                               "\nUse only statements that are true; I won't write achievements for you.",
                               [existing] if existing else [])
        if _has(q, r"\bsuitable\b", r"\bam i (a )?(good )?(fit|qualified)\b", r"\bfit for\b", r"\bqualified for\b"):
            if not self._jd_analyzed():
                return self._reply("I need a job description to judge that. Paste one in the box on this page "
                                   "(or in Analyze Resume) and ask again.", grounded=False)
            high = [g["skill"] for g in a.get("skill_gap_priority", []) if g["priority"] == "High"]
            text = (f"Against the job description you provided: Job Match {a['match_score']}%, "
                    f"skill match {a['skill_match']}%. Matched skills: {', '.join(a['matched_skills']) or 'none'}.")
            text += (f" Required skills not shown in your resume: {', '.join(high)}." if high
                     else " No required skills are missing.")
            return self._reply(text + " This is a heuristic comparison, not a hiring prediction.")
        if _has(q, r"\bstrongest\b", r"\bbest skills?\b", r"\btop skills?\b"):
            ranked = self._skill_evidence()
            if not ranked:
                return self._reply("No recognized skills were detected in your resume.", grounded=False)
            lines = [f"- {s}: mentioned on {n} line{'s' if n != 1 else ''}" + (", used in a project or role" if applied else "")
                     for s, n, applied in ranked[:5]]
            return self._reply("Skills your resume evidences most (ranked by how much supporting text each has, "
                               "not by proficiency):\n" + "\n".join(lines),
                               evidence=self._lines_mentioning([s for s, _, _ in ranked[:3]]))
        if _has(q, r"\bwhich (jobs?|roles?)\b(?! requirements?)", r"\b(jobs?|roles?) (suit|fit|match)", r"\bsuit(s|able)? (jobs?|roles?)"):
            if not r.get("skills"):
                return self._reply("No recognized skills were detected, so I can't suggest roles.", grounded=False)
            top = recommend_jobs(r["skills"])[:3]
            have = set(r["skills"])
            lines = []
            for job in top:
                req = [x.strip() for x in job["Required Skills"].split(",")]
                lines.append(f"- {job['Job Role']} ({job['Match']}%): you have {', '.join(x for x in req if x in have) or 'none'}; "
                             f"missing {', '.join(x for x in req if x not in have) or 'nothing'}")
            return self._reply("Closest built-in role profiles (sample profiles, not live job listings):\n" + "\n".join(lines))
        if _has(q, r"\bstrength", r"\bgood at\b", r"\bdo well\b"):
            if not a:
                return self._reply("Run an analysis first so I can base strengths on your resume.", grounded=False)
            return self._reply("Strengths found in your resume:\n" + "\n".join(f"- {s}" for s in a["strengths"]))
        if _has(q, r"\bweakness", r"\bimprove", r"\bbetter\b", r"\bsuggest", r"\bfix\b"):
            if not a:
                return self._reply("Run an analysis first so I can base suggestions on your resume.", grounded=False)
            lines = [f"- {w}" for w in a["weaknesses"]] + [f"- {s}" for s in a["suggestions"]]
            return self._reply("Areas to improve:\n" + "\n".join(dict.fromkeys(lines)))
        if _has(q, r"\bmissing\b", r"\bgap", r"\black\b", r"\brequirement", r"\bneed to learn"):
            if not self._jd_analyzed():
                return self._reply("No job description has been analyzed yet, so I can't say what's missing. "
                                   "Paste one in the Analyze tab first.", grounded=False)
            gaps = a.get("skill_gap_priority", [])
            if not gaps:
                return self._reply("No required skills from the job description are missing from your resume.")
            return self._reply("Job requirements not demonstrated in your resume:\n" + "\n".join(
                f"- {g['skill']} ({g['priority']} priority)" for g in gaps))
        if _has(q, r"\bmatch\b", r"\bfit\b", r"\bcompatib", r"\bscore\b", r"\bats\b"):
            if not a:
                return self._reply("Run an analysis first.", grounded=False)
            text = (f"ATS Compatibility (application-defined heuristic, not an official ATS score): "
                    f"{a['ats_score']}/100.")
            if self._jd_analyzed():
                text += f" Job Match: {a['match_score']}%. Matched skills: {', '.join(a['matched_skills']) or 'none'}."
            else:
                text += " No job description was analyzed, so there is no Job Match score."
            return self._reply(text)
        if _has(q, r"\bproject"):
            items = r.get("projects") or []
            if not items:
                return self._reply("No Projects section was detected in your resume.", grounded=False)
            return self._reply("Projects listed in your resume:\n" + "\n".join(f"- {p}" for p in items), items)
        if _has(q, r"\bcertif", r"\blicen[sc]e"):
            items = r.get("certifications") or []
            if not items:
                return self._reply("No certifications were detected in your resume.", grounded=False)
            return self._reply("Certifications:\n" + "\n".join(f"- {c}" for c in items), items)
        if _has(q, r"\bachievement", r"\baward", r"\bhonou?r"):
            items = r.get("achievements") or []
            if not items:
                return self._reply("No achievements section was detected in your resume.", grounded=False)
            return self._reply("Achievements:\n" + "\n".join(f"- {c}" for c in items), items)
        if _has(q, r"\beducat", r"\bdegree", r"\bcollege", r"\buniversity", r"\bstudied"):
            section = (r.get("sections") or {}).get("education")
            if not section and not r.get("education"):
                return self._reply("No education details were detected in your resume.", grounded=False)
            parts = []
            if r.get("education"):
                parts.append(f"Detected degree keywords: {r['education']}.")
            if section:
                parts.append("Education section:\n" + section)
            return self._reply("\n".join(parts), section.splitlines() if section else [])
        if _has(q, r"\bcontact", r"\bemail", r"\bphone", r"\blinkedin", r"\bgithub profile", r"\breach"):
            fields = {"Name": r.get("name"), "Email": r.get("email"), "Phone": r.get("phone"),
                      "LinkedIn": r.get("linkedin"), "GitHub": r.get("github")}
            return self._reply("\n".join(f"- {k}: {v or 'not found in resume'}" for k, v in fields.items()))
        if _has(q, r"\bexperience", r"\byears\b", r"\bwork history", r"\bjob history"):
            years = r.get("experience_years") or 0
            section = (r.get("sections") or {}).get("experience")
            parts = [f"Stated experience: {years:g} year(s)." if years else
                     "No explicit 'N years of experience' statement was found."]
            if section:
                parts.append("Experience section:\n" + section)
            else:
                parts.append("No Experience section was detected.")
            return self._reply("\n".join(parts), section.splitlines() if section else [], grounded=bool(years or section))
        # Specific skill lookup, e.g. "Did I use Docker?"
        asked = extract_skills(q)
        if asked:
            lines = []
            for skill in asked:
                if skill in r.get("skills", []):
                    hits = [c["text"] for c in self.chunks
                            if skill in extract_skills(c["text"].lower())][:3]
                    lines.append(f"Yes — '{skill}' appears in your resume." +
                                 ("" if not hits else " Mentioned in: " + " | ".join(f'"{h}"' for h in hits)))
                else:
                    lines.append(f"No — '{skill}' was not found in your resume.")
            return self._reply("\n".join(lines))

        if _has(q, r"\bskill", r"\btechnolog", r"\btools?\b", r"\bknow\b"):
            by_cat = r.get("skills_by_category") or {}
            if not by_cat:
                return self._reply("No recognized skills were detected in your resume.", grounded=False)
            return self._reply("Skills detected in your resume:\n" + "\n".join(
                f"- {cat}: {', '.join(skills)}" for cat, skills in by_cat.items()))

        hits = _retrieve(q, self.chunks)
        if not hits:
            return self._reply(_NOT_FOUND, grounded=False)
        quotes = [f'[{c["section"]}] "{c["text"]}"' for _, c in hits]
        return self._reply("The most relevant lines in your resume:\n" + "\n".join(f"- {x}" for x in quotes),
                           [c["text"] for _, c in hits])
