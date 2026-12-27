"""Recruiter workspace (explainable ranking) and resume version comparison."""
import pandas as pd
import streamlit as st

from services.analyzer import analyze_resume, compare_resumes, explain_changes
from services.parser import ResumeParsingError, parse_resume
from ui import components as c
from ui.job_description import active_job_description, active_job_description_revision
from ui.pages import semantic_enabled

_ERROR_ROW = {"Match Score": 0, "ATS Score": 0, "Matched Skills": 0, "Skill Gaps": "Error",
              "Keyword Alignment": "N/A", "Experience Alignment": "N/A", "Education Alignment": "N/A"}


def _na(score):
    return score if score is not None else "N/A"


def _rank_row(position, row):
    failed = row["Skill Gaps"] == "Error"
    body = (f'<div class="meta" style="grid-column:3 / span 2;text-align:left">{c.e(row["Recommended Role"])}</div>' if failed else
            f'<div>{c.bar("Job match", row["Match Score"])}{c.bar("ATS compatibility", row["ATS Score"])}</div>'
            f'<div class="meta">{row["Matched Skills"]} matched · {row["Skill Gaps"]} gaps</div>')
    sub = "Could not be analyzed" if failed else f'Suggested role: {row["Recommended Role"]}'
    return (f'<div class="rl-rank{" top" if position == 1 and not failed else ""}"><div class="n">{position}</div>'
            f'<div class="who"><b>{c.e(row["Candidate"])}</b><span>{c.e(sub)}</span></div>{body}</div>')


def render_recruiter():
    c.page_header("Recruiter workspace", "Rank candidates against one job. This is decision support: it scores skills, keywords "
                  "and stated experience only, never personal characteristics, and should not replace human review.", "Recruiting")
    job = active_job_description()
    if job:
        st.caption("Ranking uses the active Job Description entered in Resume Analyzer.")
    else:
        st.info("Set an active Job Description in Resume Analyzer before ranking candidates.")
    resumes = st.file_uploader("Upload multiple resumes", type=["pdf", "docx", "txt"], accept_multiple_files=True, key="multi")
    if resumes and not job.strip():
        st.warning("Please paste a job description before ranking candidates.")
    if resumes and job.strip() and st.button("Rank candidates", type="primary", key="rank_go"):
        rows, details = [], {}
        with st.status("Ranking candidates", expanded=False) as status:
            for file in resumes:
                try:
                    r = parse_resume(file)
                    a = analyze_resume(r, job, use_semantic=semantic_enabled())
                    fit = a["job_fit_breakdown"]
                    name = r.get("name") or file.name
                    if name in details:
                        name = f"{name} ({file.name})"
                    rows.append({"Candidate": name, "Match Score": a["match_score"], "ATS Score": a["ats_score"],
                                 "Matched Skills": len(a["matched_skills"]), "Skill Gaps": len(a["missing_skills"]),
                                 "Keyword Alignment": fit["keyword_alignment"]["score"],
                                 "Experience Alignment": _na(fit["experience_alignment"]["score"]),
                                 "Education Alignment": _na(fit["education_alignment"]["score"]),
                                 "Recommended Role": a["recommended_roles"][0] if a["recommended_roles"] else "N/A"})
                    details[name] = a
                except ResumeParsingError as e:
                    rows.append({"Candidate": file.name, **_ERROR_ROW, "Recommended Role": str(e)})
                except Exception as e:
                    rows.append({"Candidate": file.name, **_ERROR_ROW, "Recommended Role": f"Unexpected error: {e}"})
            status.update(label=f"Ranked {len(rows)} resume(s)", state="complete")
        # Kept in session memory only so the filters below survive reruns.
        st.session_state["recruiter_rows"], st.session_state["recruiter_details"] = rows, details
        st.session_state["recruiter_job_description_revision"] = active_job_description_revision()

    if not st.session_state.get("recruiter_rows"):
        return c.empty_state("Upload resumes and paste a job description to rank candidates.")
    if st.session_state.get("recruiter_job_description_revision") != active_job_description_revision():
        return st.warning("The active Job Description changed. Rerank candidates to refresh their match results.")
    details = st.session_state.get("recruiter_details", {})
    full = pd.DataFrame(st.session_state["recruiter_rows"])
    ok = full[full["Skill Gaps"] != "Error"]
    c.kpi_row([{"label": "Candidates", "value": len(full)},
               {"label": "Top job match", "value": int(ok["Match Score"].max()) if len(ok) else "—", "suffix": "%" if len(ok) else ""},
               {"label": "Average job match", "value": int(round(ok["Match Score"].mean())) if len(ok) else "—", "suffix": "%" if len(ok) else ""}])

    f1, f2, f3 = st.columns([2, 1, 1])
    query = f1.text_input("Search candidates", key="recruiter_search")
    min_score = f2.slider("Minimum match score", 0, 100, 0, key="recruiter_min")
    sort_by = f3.selectbox("Sort by", ["Match Score", "ATS Score", "Matched Skills", "Candidate"], key="recruiter_sort")
    df = full[full["Candidate"].str.contains(query, case=False, regex=False)] if query else full
    df = df[df["Match Score"] >= min_score].sort_values(sort_by, ascending=(sort_by == "Candidate")).reset_index(drop=True)
    if df.empty:
        return st.info("No candidates match the current filters.")

    c.section_title("Ranking")
    c.html("".join(_rank_row(i + 1, row) for i, row in df.iterrows()))
    st.caption("Match Score and ATS Score use the same methodology as Analyze Resume. Alignment factors are diagnostics, not separate rankings.")
    st.download_button("Download ranking (CSV)", df.to_csv(index=False), "candidate_ranking.csv", "text/csv", key="rank_csv")

    top = df.sort_values("Match Score", ascending=False).iloc[0]
    high = [g for g in details.get(top["Candidate"], {}).get("skill_gap_priority", []) if g["priority"] == "High"]
    if high:
        with st.expander(f"Why {top['Candidate']} still has gaps for this role"):
            for g in high:
                st.write(f"**{g['skill']}** ({g['priority']} priority): {g['reason']}")

    c.section_title("Candidate detail")
    chosen = st.selectbox("Candidate", list(df["Candidate"]), key="recruiter_detail")
    detail = details.get(chosen)
    if detail:
        row = df[df["Candidate"] == chosen].iloc[0]
        left, right = st.columns(2, gap="large")
        with left:
            c.html(c.panel(c.bars([("Skill match", detail["skill_match"], "overlap with the job's skills"),
                                   (f"Similarity ({detail['matching_method']})", detail["semantic_score"]),
                                   ("Keyword match", detail["keyword_score"]), ("ATS compatibility", detail["ats_score"]),
                                   ("Education alignment", None if row["Education Alignment"] == "N/A" else row["Education Alignment"]),
                                   ("Experience alignment", None if row["Experience Alignment"] == "N/A" else row["Experience Alignment"])]),
                           f"Why this score: job match {detail['match_score']}%"))
            st.caption("Job Match = 55% skill match + 30% similarity + 15% keyword match, blended 75/25 with ATS compatibility.")
        with right:
            c.html(c.panel('<div class="rl-kpi-label">Matched skills</div>' + c.chips(detail["matched_skills"], "good", empty="None")
                           + '<div class="rl-kpi-label" style="margin-top:.6rem">Missing skills</div>' + c.chips(detail["missing_skills"], "bad", empty="None")))
        s_col, w_col = st.columns(2, gap="large")
        with s_col:
            c.html(c.panel(c.bullet_list(detail["strengths"], "good"), "Strengths"))
        with w_col:
            c.html(c.panel(c.bullet_list(detail["weaknesses"], "warn"), "Weaknesses"))


def render_compare():
    c.page_header("Compare resume versions", "See whether a revision actually improved the metrics, and why.", "Recruiting")
    jd = active_job_description()
    if jd:
        st.caption("Comparison uses the active Job Description entered in Resume Analyzer.")
    else:
        st.info("No active Job Description. Comparison will use ATS and resume-quality scores only.")
    files = st.file_uploader("Resume versions (the first file is the baseline)", type=["pdf", "docx", "txt"],
                             accept_multiple_files=True, key="compare_files")
    if files and len(files) < 2:
        st.caption("Add at least one more version to compare.")
    if len(files or []) >= 2 and st.button("Compare versions", type="primary", key="compare_go"):
        try:
            with st.status("Comparing versions", expanded=False) as status:
                parsed = [(f.name, parse_resume(f)) for f in files[:4]]
                analyzed = [(name, r, analyze_resume(r, jd, use_semantic=semantic_enabled())) for name, r in parsed]
                status.update(label=f"Compared {len(analyzed)} versions", state="complete")
            base_name, base_r, base_res = analyzed[0]
            c.section_title(f"Baseline: {base_name}")
            c.html(c.panel(f'<div style="display:flex;gap:2rem;flex-wrap:wrap">{c.score_ring(base_res["match_score"], "Job match")}'
                           f'{c.score_ring(base_res["ats_score"], "ATS compatibility")}</div>'))
            for name, r, res in analyzed[1:]:
                comp = compare_resumes(base_r, base_res, r, res)
                c.section_title(f"{name} vs. baseline")
                rows = "".join(
                    f'<div class="rl-field"><span>{c.e(m["Metric"])}</span><b>{c.e(m["Version A"])} → {c.e(m["Version B"])} '
                    f'{c.chip(("+" if m["Difference"] > 0 else "") + format(m["Difference"], "g"), c.delta_tone(m["Metric"], m["Difference"]))}</b></div>'
                    for m in comp["metrics"])
                c.html(c.panel(f'<div class="rl-fields">{rows}</div>'))
                c.html('<div class="rl-kpi-label" style="margin-top:.8rem">What changed</div>'
                       + c.bullet_list(explain_changes(base_r, base_res, r, res)))
                if comp["skills_resolved_in_b"]:
                    st.success("Skills now shown that were missing in the baseline: " + ", ".join(comp["skills_resolved_in_b"]))
                if comp["skills_newly_missing_in_b"]:
                    st.warning("Skills in the baseline that are missing here: " + ", ".join(comp["skills_newly_missing_in_b"]))
            if len(files) > 4:
                st.caption("Only the first four versions were compared.")
        except ResumeParsingError as e:
            st.error(f"⚠️ {e}")
        except Exception as e:
            st.error(f"Unexpected error while comparing resumes: {e}")
    elif not files:
        c.empty_state("Upload two to four versions of a resume. The first is the baseline the others are compared to.")
