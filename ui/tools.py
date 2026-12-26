"""Career tools: resume builder, job recommendations, skill roadmap, mock interview."""
import streamlit as st

from services import builder
from services.analyzer import analyze_resume, build_resume_suggestion_records
from services.interview import CATEGORIES, ROLES, evaluate_answer, generate_questions, summarize_session
from services.recommender import fetch_live_jobs, match_live_job, recommend_jobs
from services.roadmap import build_learning_roadmap
from ui import components as c
from ui.pages import need_analysis, semantic_enabled

# --------------------------------------------------------------------------- builder
_FIELDS = ["name", "email", "phone", "location", "linkedin", "github", "summary"]
_KEYS = [f"b_{f}" for f in _FIELDS] + ["b_skills", "b_education", "b_experience", "b_projects",
                                         "b_certifications", "b_achievements", "b_template"]


def _load_builder(resume):
    """(Re)fill the editor from a parsed resume, or blank when there is none."""
    doc = builder.from_parsed(resume) if resume else builder.empty_resume()
    values = {f"b_{f}": doc[f] for f in _FIELDS}
    values["b_skills"] = ", ".join(doc["skills"])
    for key in ("education", "experience", "projects"):
        values[f"b_{key}"] = builder.entries_to_text(doc[key])
    for key in ("certifications", "achievements"):
        values[f"b_{key}"] = "\n".join(doc[key])
    values["b_template"] = st.session_state.get("b_template", "Classic")
    st.session_state["builder_data"] = dict(values)
    st.session_state.update(values)


def render_builder():
    c.page_header("Resume builder", "Edit on the left, see the formatted resume on the right, then export. "
                  "Only include information that is true.", "Career tools")
    resume, result = st.session_state.get("resume"), st.session_state.get("result")
    # Widget state is discarded when this page isn't shown, so edits are kept in
    # a plain dict and restored into the widgets on each visit.
    if "builder_data" not in st.session_state:
        _load_builder(resume)
    for key in _KEYS:
        if key not in st.session_state:
            st.session_state[key] = st.session_state["builder_data"].get(key, "Classic" if key == "b_template" else "")
    if resume:
        st.button("Reset from analyzed resume", on_click=_load_builder, args=(resume,), key="builder_reset")
    else:
        st.caption("Tip: analyze a resume first and this form is pre-filled with its parsed content.")

    edit, preview = st.columns([1, 1], gap="large")
    with edit:
        c1, c2 = st.columns(2)
        c1.text_input("Full name", key="b_name")
        c2.text_input("Email", key="b_email")
        c1.text_input("Phone", key="b_phone")
        c2.text_input("Location", key="b_location")
        c1.text_input("LinkedIn", key="b_linkedin")
        c2.text_input("GitHub", key="b_github")
        st.text_area("Summary", key="b_summary", height=90)
        st.text_input("Skills (comma-separated)", key="b_skills")
        st.caption("For entries below: the first line is the heading, following lines are bullets; leave a blank line between entries.")
        st.text_area("Education", key="b_education", height=100)
        st.text_area("Experience", key="b_experience", height=140)
        st.text_area("Projects", key="b_projects", height=140)
        st.text_area("Certifications (one per line)", key="b_certifications", height=80)
        st.text_area("Achievements (one per line)", key="b_achievements", height=80)

    st.session_state["builder_data"] = {k: st.session_state[k] for k in _KEYS}
    skills = [s.strip() for s in st.session_state["b_skills"].split(",") if s.strip()]
    doc = {f: st.session_state[f"b_{f}"].strip() for f in _FIELDS}
    doc.update(skills=skills,
               education=builder.parse_entries(st.session_state["b_education"]),
               experience=builder.parse_entries(st.session_state["b_experience"]),
               projects=builder.parse_entries(st.session_state["b_projects"]),
               certifications=builder.split_lines(st.session_state["b_certifications"]),
               achievements=builder.split_lines(st.session_state["b_achievements"]))

    with preview:
        template = st.selectbox("Template", list(builder.TEMPLATES), key="b_template")
        if result and st.checkbox("Put job-relevant skills first (reorders only, never adds)", key="b_reorder"):
            doc["skills"] = builder.reorder_skills_for_job(doc["skills"], result.get("matched_skills", []))
        c.html(builder.to_html(doc, template))
        for warning in builder.validate(doc):
            st.warning(warning)
        d1, d2 = st.columns(2)
        safe_name = (doc["name"] or "resume").replace(" ", "_")
        d1.download_button("Download DOCX", builder.to_docx(doc, template), f"{safe_name}.docx",
                           "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                           **c.stretch())
        try:
            pdf_bytes = builder.to_pdf(doc, template)
        except Exception as e:  # reportlab missing or blocked by the OS: DOCX still works
            pdf_bytes = None
            d2.warning(f"PDF export isn't available on this computer ({type(e).__name__}). Use the DOCX download.")
        if pdf_bytes is not None:
            d2.download_button("Download PDF", pdf_bytes, f"{safe_name}.pdf", "application/pdf", **c.stretch())
        with st.expander("Job-specific hints"):
            c.html(c.bullet_list(builder.optimization_hints(doc, result)))

    c.section_title("AI-powered resume suggestions")
    st.caption("Suggestions use resume evidence only. Accepting a change never overwrites your uploaded resume.")
    target_jd = st.text_area("Optional target job description", key="builder_suggestion_jd",
                             value=st.session_state.get("jd_text", ""), height=120)
    suggestion_result = result
    if st.button("Analyze suggestions", key="builder_analyze_suggestions"):
        if resume:
            suggestion_result = analyze_resume(resume, target_jd, use_semantic=semantic_enabled())
            st.session_state["builder_suggestion_result"] = suggestion_result
            st.session_state["jd_text"] = target_jd
    elif "builder_suggestion_result" in st.session_state:
        suggestion_result = st.session_state["builder_suggestion_result"]

    suggestions = build_resume_suggestion_records(resume or {}, suggestion_result,
                                                  target_jd if target_jd else "")
    accepted_ids = set(st.session_state.setdefault("builder_suggestion_accepted", []))
    rejected_ids = set(st.session_state.setdefault("builder_suggestion_rejected", []))

    for record in suggestions:
        key = record["id"]
        decision_key = f"suggestion_decision_{key}"
        current = "Accept" if key in accepted_ids else "Reject" if key in rejected_ids else "Pending"
        c.html(c.panel(
            f'<div class="rl-kpi-label">{c.e(record["category"])}</div>'
            f'<b>Original</b><p style="margin:.35rem 0">{c.e(record["original"])}</p>'
            f'<b>Suggested improvement</b><p style="margin:.35rem 0">{c.e(record["suggested"])}</p>'
            f'<b>Why</b><p style="margin:.35rem 0">{c.e(record["reason"])}</p>'
            f'<b>Benefit</b><p style="margin:.35rem 0">{c.e(record["benefit"])}</p>'
            + (('<p class="rl-sub"><b>More information required:</b> Only add details that you can verify.</p>'
                if record["needs_user_info"] else ""))))
        decision = st.radio("Suggestion decision", ["Pending", "Accept", "Reject"],
                            index=["Pending", "Accept", "Reject"].index(current),
                            horizontal=True, key=decision_key)
        if decision == "Accept":
            accepted_ids.add(key)
            rejected_ids.discard(key)
        elif decision == "Reject":
            rejected_ids.add(key)
            accepted_ids.discard(key)
        else:
            accepted_ids.discard(key)
            rejected_ids.discard(key)
    st.session_state["builder_suggestion_accepted"] = list(accepted_ids)
    st.session_state["builder_suggestion_rejected"] = list(rejected_ids)

    if st.button("Apply accepted changes", key="builder_apply_suggestions", type="primary"):
        applied = []
        for record in suggestions:
            if record["id"] in accepted_ids and record.get("applyable"):
                target = record.get("apply_target")
                if target and target in st.session_state:
                    st.session_state[target] = record["apply_value"]
                    applied.append(record["category"])
        if applied:
            st.success("Applied accepted evidence-grounded changes. Review the builder before exporting.")
        else:
            st.info("No safely applicable changes were accepted. Editorial and missing-information suggestions require manual review.")


# --------------------------------------------------------------------------- jobs
def render_jobs():
    c.page_header("Job recommendations", "Find genuine vacancies and compare them with the currently analyzed resume.", "Career tools")
    resume = st.session_state.get("resume")
    if not resume:
        return need_analysis("Job recommendations")
    c.html(c.callout("Genuine live listings from Remotive",
                     "Listings are fetched from a public, no-key job source and retain the original application URL. "
                     "Use the source link to confirm availability and application requirements."))

    role = st.text_input("Job role", key="jobs_live_role", placeholder="e.g. Python Developer")
    location = st.text_input("Location", key="jobs_live_location", placeholder="e.g. Europe or leave blank")
    c1, c2, c3 = st.columns(3)
    employment = c1.selectbox("Employment type", ["Any", "Full time", "Part time", "Contract", "Remote"],
                              key="jobs_live_employment")
    experience_filter = c2.selectbox("Experience", ["Any", "Meets resume", "Missing experience", "Not specified"],
                                     key="jobs_live_experience")
    minimum = c3.slider("Minimum match", 0, 100, 0, key="jobs_live_min")
    refresh = st.button("Refresh live listings", key="jobs_live_refresh")

    import time
    cache = st.session_state.get("jobs_live_cache")
    cache_age = int(time.time()) - int(cache.get("fetched_at", 0)) if cache else 999999
    query_key = f"{role}|{location}|{employment}"
    should_fetch = refresh or cache is None or cache.get("query_key") != query_key or cache_age >= 1800
    if should_fetch:
        cache = fetch_live_jobs(role=role, location=location,
                                employment_type="" if employment == "Any" else employment,
                                limit=50)
        cache["query_key"] = query_key
        st.session_state["jobs_live_cache"] = cache

    rows = []
    if not cache["ok"]:
        st.warning(cache["error"])
        c.empty_state("No live listings are available right now. Try refreshing later.")
    elif not cache["jobs"]:
        c.empty_state("No listings were returned by the live source.")
    else:
        status = "Live result" if should_fetch else "Cached result"
        st.caption(f"{status} · Source: Remotive · Fetched {cache['fetched_at']}")
        for listing in cache["jobs"]:
            listing_row = dict(listing)
            listing_row.update(match_live_job(resume, listing))
            rows.append(listing_row)
        if experience_filter != "Any":
            expected = experience_filter
            rows = [row for row in rows if
                    (expected == "Meets resume" and row["experience_status"] == "Meets") or
                    (expected == "Missing experience" and row["experience_status"].startswith("Needs")) or
                    (expected == "Not specified" and row["experience_status"] == "Not specified")]
        rows = [row for row in rows if row["match_score"] >= minimum]
        rows.sort(key=lambda row: row["match_score"], reverse=True)
        if not rows:
            c.empty_state("No listings meet the selected resume and filter criteria.")

    if rows:
        for row in range(0, len(rows), 2):
            cols = st.columns(2, gap="medium")
            for col, job in zip(cols, rows[row:row + 2]):
                summary = job["description"][:420].rstrip()
                if len(job["description"]) > 420:
                    summary += "..."
                with col:
                    c.html(c.panel(
                        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:.8rem">'
                        f'<div><h4 style="margin:0">{c.e(job["title"])}</h4>'
                        f'<p class="rl-sub" style="margin:.2rem 0">{c.e(job["company"])} · {c.e(job["location"])}</p></div>'
                        f'{c.chip(str(job["match_score"]) + "% match", c.tone_for(job["match_score"]))}</div>'
                        f'{c.bar("Resume match", job["match_score"])}'
                        f'<p style="font-size:.86rem">{c.e(summary)}</p>'
                        f'<div class="rl-kpi-label">Matched skills</div>{c.chips(job["matched_skills"], "good", empty="None detected")}'
                        f'<div class="rl-kpi-label" style="margin-top:.5rem">Missing requirements</div>{c.chips(job["missing_skills"], "bad", empty="None detected")}'
                        f'<p class="rl-sub" style="font-size:.82rem;margin:.7rem 0">{c.e(job["reason"])}</p>'
                        f'<p class="rl-sub" style="font-size:.82rem;margin:.4rem 0"><b>Employment:</b> {c.e(job["employment_type"] or "Not specified")}</p>'
                        f'<p class="rl-sub" style="font-size:.82rem;margin:.4rem 0"><b>Posted:</b> {c.e(job["posting_date"] or "Not provided")} · {c.e(job["source"])}</p>'
                        f'<a href="{c.e(job["application_url"])}" target="_blank" rel="noopener noreferrer">View original application</a>'))

    c.section_title("Compare with a specific job description")
    jd = st.text_area("Paste a job description", key="jobs_jd", height=150)
    if st.button("Compare", key="jobs_compare"):
        if not jd.strip():
            st.warning("Paste a job description first.")
        else:
            res = analyze_resume(resume, jd, use_semantic=semantic_enabled())
            title = res["job_description_insights"]["job_title"] or "this job"
            c.html(c.panel(f'<div style="display:flex;gap:2rem;flex-wrap:wrap;align-items:center">{c.score_ring(res["match_score"], "Job match")}'
                           f'<div style="flex:1;min-width:240px"><h4 style="margin:0 0 .4rem 0">{c.e(title)}</h4>'
                           f'<div class="rl-kpi-label">Matched</div>{c.chips(res["matched_skills"], "good", empty="None")}'
                           f'<div class="rl-kpi-label" style="margin-top:.5rem">Missing</div>{c.chips(res["missing_skills"], "bad", empty="None")}</div></div>'))


# --------------------------------------------------------------------------- roadmap
def render_roadmap():
    c.page_header("Skill roadmap", "A learning plan for the skills your target job asks for and your resume doesn't show yet.",
                  "Career tools")
    result = st.session_state.get("result")
    if not result:
        return need_analysis("The roadmap")
    gaps = result.get("skill_gap_priority", [])
    matched, missing = result["matched_skills"], result["missing_skills"]
    if not gaps:
        return c.empty_state("No skill gaps to plan for. Paste a job description in <b>Analyze Resume</b> to compare.")
    total = len(matched) + len(missing)
    coverage = round(len(matched) / total * 100) if total else 0
    c.html(c.panel(f'<div style="display:flex;gap:2rem;flex-wrap:wrap;align-items:center">{c.score_ring(coverage, "Skill coverage")}'
                   f'<div style="flex:1;min-width:260px"><div class="rl-kpi-label">Demonstrated</div>{c.chips(matched, "good", empty="None")}'
                   f'<div class="rl-kpi-label" style="margin-top:.6rem">To learn</div>{c.chips(missing, "bad")}</div></div>'))
    levels = st.multiselect("Show priorities", ["High", "Medium", "Low"], default=["High", "Medium", "Low"], key="roadmap_levels")
    plan = build_learning_roadmap([g for g in gaps if g["priority"] in levels])
    if not plan["phases"]:
        return c.empty_state("No skills at the selected priorities.")
    c.section_title("Roadmap")
    c.html(c.timeline([{"title": ph["title"], "meta": f"{len(ph['steps'])} skill(s)",
                        "detail": ", ".join(s["skill"] for s in ph["steps"])} for ph in plan["phases"]]))
    for phase in plan["phases"]:
        c.section_title(phase["title"])
        for step in phase["steps"]:
            with st.expander(f"{step['skill']} · {step['priority']} priority"):
                st.write(step["why"])
                c.html('<div class="rl-kpi-label">What to learn</div>' + c.bullet_list(step["what_to_learn"]))
                st.write(f"**Practice idea:** {step['practice_idea']}")
                if step["resource"]:
                    st.markdown(f"**Resource:** [{step['resource']['name']}]({step['resource']['url']})")
                st.caption(step["resume_note"])


# --------------------------------------------------------------------------- interview
def _step(delta):
    session = st.session_state.get("interview")
    if session:
        session["index"] = max(0, min(len(session["questions"]) - 1, session["index"] + delta))


def render_interview():
    c.page_header("Mock interview", "Practice answers and get transparent, criteria-based feedback.", "Career tools")
    resume = st.session_state.get("resume") or {}
    session = st.session_state.get("interview")
    with st.expander("Interview setup", expanded=not session):
        role = st.selectbox("Role", ROLES, key="iv_role")
        categories = st.multiselect("Question types", CATEGORIES, default=CATEGORIES, key="iv_cats")
        per_cat = st.slider("Questions per type", 1, 3, 2, key="iv_per")
        if not resume:
            st.caption("Analyze a resume to add project- and experience-based questions from your own resume.")
        if st.button("Start new interview", type="primary", key="iv_start"):
            st.session_state["interview"] = {"questions": generate_questions(resume, role, categories, per_cat),
                                             "evals": {}, "index": 0}
            for key in [k for k in st.session_state if str(k).startswith("ans_")]:
                del st.session_state[key]
            session = st.session_state["interview"]
    if not session:
        return c.empty_state("Choose a role and start an interview.")
    if not session["questions"]:
        return st.warning("No questions for those settings. Pick more question types.")

    questions, idx = session["questions"], session["index"]
    q = questions[idx]
    st.progress((idx + 1) / len(questions))
    c.html(c.panel(f'<div class="rl-kpi-label">Question {idx + 1} of {len(questions)} · {c.chip(q["category"], "accent")}</div>'
                   f'<h3 style="margin:.5rem 0 0 0">{c.e(q["question"])}</h3>'))
    st.text_area("Your answer", key=f"ans_{q['id']}", height=170, label_visibility="collapsed",
                 placeholder="Type your answer as you would say it in an interview.")
    nav1, nav2, nav3 = st.columns([1, 1, 2])
    nav1.button("Previous", on_click=_step, args=(-1,), disabled=idx == 0, **c.stretch(), key="iv_prev")
    nav2.button("Next", on_click=_step, args=(1,), disabled=idx == len(questions) - 1, **c.stretch(), key="iv_next")
    if nav3.button("Evaluate this answer", type="primary", **c.stretch(), key="iv_eval"):
        text = st.session_state.get(f"ans_{q['id']}", "")
        if text.strip():
            session["evals"][q["id"]] = evaluate_answer(q, text)
        else:
            st.warning("Write an answer first.")

    evaluation = session["evals"].get(q["id"])
    if evaluation:
        c.section_title("Feedback")
        r1, r2 = st.columns([1, 2], gap="large")
        r1.markdown(c.score_ring(evaluation["score"], "Answer score"), unsafe_allow_html=True)
        with r2:
            c.html(c.bars([(cr["name"], round(cr["earned"] / cr["weight"] * 100), f'{cr["earned"]:g} of {cr["weight"]} points · {cr["note"]}')
                           for cr in evaluation["criteria"]]) if evaluation["criteria"] else "")
        if evaluation["strengths"]:
            c.html('<div class="rl-kpi-label">What worked</div>' + c.bullet_list(evaluation["strengths"], "good"))
        if evaluation["improvements"]:
            c.html('<div class="rl-kpi-label" style="margin-top:.6rem">To improve</div>' + c.bullet_list(evaluation["improvements"], "warn"))

    summary = summarize_session(list(session["evals"].values()))
    if summary["answered"]:
        c.section_title("Performance summary")
        c.kpi_row([{"label": "Average score", "value": summary["average"], "suffix": "/100"},
                   {"label": "Answers evaluated", "value": summary["answered"], "hint": f"of {len(questions)} questions"}])
        c.html(c.panel(c.bars(list(summary["by_category"].items())), "By question type"))
        if summary["focus_areas"]:
            st.write("**Focus next on:** " + ", ".join(summary["focus_areas"]))
        st.caption("Feedback is practice guidance from visible criteria, not a prediction of a real interviewer's score.")
