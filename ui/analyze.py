"""Analyze Resume: upload workspace and the tabbed results view."""
import json
from datetime import datetime
from uuid import uuid4

import streamlit as st

from services.analyzer import analyze_resume, build_resume_improvements
from services.database import DatabaseError, save_analysis
from services.parser import ResumeParsingError, parse_resume
from services.recommender import recommend_jobs
from ui import components as c
from ui.job_description import active_job_description, set_active_job_description, sync_active_job_description_from_analyzer
from ui.pages import active_resume_context, clear_resume_session_state, go_to, semantic_enabled

SECTION_NAMES = ["summary", "objective", "education", "experience", "projects",
                 "skills", "certifications", "achievements", "publications"]
FACTORS = [("contact_information", "Contact information"), ("section_completeness", "Section completeness"),
           ("skills_coverage", "Skills coverage"), ("keyword_coverage", "Keyword coverage"),
           ("content_quality", "Content quality")]


def render_analyze(user):
    c.page_header("Analyze a resume", "Upload a resume and, optionally, paste a job description to compare against.",
                  "Resume analyzer")
    left, right = st.columns(2, gap="large")
    with left:
        uploaded = st.file_uploader("Upload Resume (PDF/DOCX/TXT)", type=["pdf", "docx", "txt"],
                                    key="resume_upload", on_change=clear_resume_session_state,
                                    args=(("resume_jd",),))
        if uploaded:
            size_kb = max(1, len(uploaded.getvalue()) // 1024)
            c.html(c.chips([uploaded.name, f"{size_kb} KB"], "accent"))
    with right:
        jd = st.text_area("Paste Target Job Description", key="resume_jd", height=190,
                          placeholder="Paste the job posting here to get a job-match score and skill gaps.",
                          on_change=sync_active_job_description_from_analyzer)
    set_active_job_description(jd)
    jd = active_job_description()
    if not jd.strip():
        st.caption("No job description yet: you'll still get an ATS compatibility score, but no job-match score.")

    if uploaded and st.button("Analyze resume", type="primary", **c.stretch()):
        clear_resume_session_state(preserve_widget_keys=("resume_jd",))
        with st.status("Analyzing resume", expanded=True) as status:
            try:
                st.write("Reading the file and extracting text")
                resume = parse_resume(uploaded)
                st.write(f"Detected {len(resume['skills'])} skills and {len([s for s in resume['sections'].values() if s])} sections")
                result = analyze_resume(resume, jd, use_semantic=semantic_enabled())
                context_id = uuid4().hex
                st.write("Scored ATS compatibility" + (" and job match" if jd.strip() else ""))
                st.session_state.update(
                    resume=resume,
                    result=result,
                    resume_context_id=context_id,
                    result_context_id=context_id,
                    analysis_job_description=jd,
                    chat_history=[],
                    chat_context_id=context_id,
                    resume_analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                if user:
                    try:
                        save_analysis(resume, result, user_id=user["id"])
                        st.write("Saved scores to history (resume text is not stored)")
                    except DatabaseError as e:
                        st.warning(f"Analysis complete, but it could not be saved to history: {e}")
                else:
                    st.caption("History is saved only for signed-in users.")
                status.update(label="Analysis complete", state="complete", expanded=False)
            except ResumeParsingError as e:
                status.update(label="Could not read this file", state="error")
                st.error(f"⚠️ {e}")
            except Exception as e:
                status.update(label="Analysis failed", state="error")
                st.error(f"Unexpected error while analyzing this resume: {e}")

    resume, result = active_resume_context()
    if resume and result:
        show_analysis(resume, result)
    else:
        c.empty_state("Upload a resume to begin. Files are processed in memory and never written to disk.")


def show_analysis(resume, result):
    overview, skills, score, improve, jobs = st.tabs(
        ["Overview", "Skills", "Score explanation", "Improvements", "Job fit & export"])
    with overview:
        _overview(resume, result)
    with skills:
        _skills(resume, result)
    with score:
        _score(result)
    with improve:
        _improvements(resume, result)
    with jobs:
        _jobs(resume, result)


def _overview(resume, result):
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        rings = (c.score_ring(result["match_score"], "Job match") + c.score_ring(result["ats_score"], "ATS compatibility"))
        c.html(c.panel(f'<div style="display:flex;gap:2.2rem;justify-content:center;flex-wrap:wrap">{rings}</div>'
                       '<p class="rl-sub" style="text-align:center;margin:.8rem auto 0 auto">ATS compatibility is an '
                       'application-defined heuristic, not an official ATS vendor score.</p>'))
    with right:
        c.kpi_row([{"label": "Skills matched", "value": len(result["matched_skills"])},
                   {"label": "Skill gaps", "value": len(result["missing_skills"])},
                   {"label": "Skills detected", "value": len(resume["skills"])}])
        c.section_title("Recommended roles")
        c.html(c.chips(result["recommended_roles"], "accent"))

    c.section_title("Candidate")
    exp = resume.get("experience_years", 0)
    c.html(c.panel(c.fields([("Name", resume.get("name")), ("Email", resume.get("email")), ("Phone", resume.get("phone")),
                             ("LinkedIn", resume.get("linkedin")), ("GitHub", resume.get("github")),
                             ("Education", resume.get("education")), ("Stated experience", f"{exp:g} years" if exp else None)])))
    s_col, w_col = st.columns(2, gap="large")
    with s_col:
        c.section_title("Strengths")
        c.html(c.panel(c.bullet_list(result["strengths"], "good")))
    with w_col:
        c.section_title("Weaknesses")
        c.html(c.panel(c.bullet_list(result["weaknesses"], "warn")))
    with st.expander("Extracted text preview"):
        st.caption("This is the text the analyzer actually saw. If it looks wrong, the file may be image-based or oddly formatted.")
        c.html(c.text_preview(resume["text"]))


def _skills(resume, result):
    m, g = st.columns(2, gap="large")
    with m:
        c.html(c.panel(c.chips(result["matched_skills"], "good", empty="None"), "Matched skills"))
    with g:
        c.html(c.panel(c.chips(result["missing_skills"], "bad", empty="No major gaps"), "Missing skills"))

    c.section_title("Skills by category")
    by_cat = resume.get("skills_by_category", {})
    if by_cat:
        rows = "".join(f'<div style="margin-bottom:.7rem"><div class="rl-kpi-label">{c.e(cat)}</div>{c.chips(items)}</div>'
                       for cat, items in by_cat.items())
        c.html(c.panel(rows))
    else:
        c.empty_state("No categorized skills detected.")

    c.section_title("Resume sections")
    sections = resume.get("sections", {})
    found = [s.title() for s in SECTION_NAMES if sections.get(s)]
    missing = [s.title() for s in SECTION_NAMES if not sections.get(s)]
    c.html(c.panel(f'<div class="rl-kpi-label">Detected</div>{c.chips(found, "good", empty="None")}'
                   f'<div class="rl-kpi-label" style="margin-top:.7rem">Not detected</div>{c.chips(missing, "", empty="None")}'))
    for label, items in (("Projects", resume.get("projects")), ("Certifications", resume.get("certifications")),
                         ("Achievements", resume.get("achievements"))):
        if items:
            with st.expander(f"{label} ({len(items)})"):
                c.html(c.bullet_list(items))

    jd_info = result["job_description_insights"]
    if jd_info["job_title"] or jd_info["required_skills"] or jd_info["preferred_skills"]:
        c.section_title("What the job description asks for")
        st.caption("Rule-based extraction. Fields show as unknown where nothing reliable was detected, never guessed.")
        minimum = f"{jd_info['min_experience_years']:g} years" if jd_info["min_experience_years"] is not None else None
        c.html(c.panel(c.fields([("Detected job title", jd_info["job_title"]),
                                 ("Education requirements", ", ".join(jd_info["education_requirements"]) or None),
                                 ("Minimum experience", minimum)])
                       + f'<div class="rl-kpi-label" style="margin-top:.7rem">Required skills</div>{c.chips(jd_info["required_skills"], "accent", empty="None detected")}'
                       + f'<div class="rl-kpi-label" style="margin-top:.7rem">Preferred skills</div>{c.chips(jd_info["preferred_skills"], "", empty="None detected")}'
                       + f'<div class="rl-kpi-label" style="margin-top:.7rem">Domain keywords</div>{c.chips(jd_info["domain_keywords"], "", empty="None detected")}'))

    if result["skill_gap_priority"]:
        c.section_title("Prioritized skill gaps")
        for gap in result["skill_gap_priority"]:
            tone = {"High": "bad", "Medium": "warn"}.get(gap["priority"], "")
            with st.expander(f"{gap['skill']} · {gap['priority']} priority"):
                c.html(c.chip(gap["priority"] + " priority", tone))
                st.write(gap["reason"])
                c.html(c.quote(gap["evidence"], "Evidence from the job description"))
                st.write(f"**Suggested action:** {gap['suggested_action']}")


def _score(result):
    bd = result["ats_breakdown"]
    c.section_title("ATS compatibility")
    st.caption("Application-defined heuristic score, not an official score from any ATS vendor. "
               "It is the plain average of the five factors below.")
    r1, r2 = st.columns([1, 1], gap="large")
    with r1:
        c.html(c.panel(c.radar(c.RADAR_LABELS, [bd[k] for k, _ in FACTORS])))
    with r2:
        exps = result["ats_factor_explanations"]
        c.html(c.panel(c.bars([(n, bd[k], exps[k]["what_it_measures"]) for k, n in FACTORS]),
                       f"Overall {bd['overall']}/100"))
    for key, name in FACTORS:
        exp = result["ats_factor_explanations"][key]
        with st.expander(f"{name} · {exp['score']}/100"):
            st.write(exp["what_it_measures"])
            if exp["detected"]:
                c.html('<div class="rl-kpi-label">Detected</div>' + c.chips(exp["detected"], "good"))
            if exp["missing"]:
                c.html('<div class="rl-kpi-label" style="margin-top:.5rem">Missing</div>' + c.chips(exp["missing"], "bad"))
            if not exp["detected"] and not exp["missing"]:
                st.caption("No specific items tracked for this factor.")

    c.section_title("ATS checks")
    st.caption("Each check shows what was detected, not just pass or fail.")
    rows = "".join(
        f'<div class="rl-field"><span>{c.chip("Pass" if i["status"] else "Improve", "good" if i["status"] else "warn")} '
        f'&nbsp;{c.e(i["check"])}</span><b style="font-weight:400;color:var(--rl-muted);max-width:60%">{c.e(i["reason"])}</b></div>'
        for i in result["ats_check_details"])
    c.html(c.panel(f'<div class="rl-fields">{rows}</div>'))

    c.section_title("How the job match is built")
    st.caption("Job Match = 55% skill overlap + 30% text similarity + 15% keyword overlap, then blended 75/25 with ATS compatibility.")
    c.html(c.panel(c.bars([("Skill match", result["skill_match"]), (f"Similarity ({result['matching_method']})", result["semantic_score"]),
                           ("Keyword match", result["keyword_score"]), ("Resume quality (ATS)", result["ats_score"])])))
    if result["job_description_insights"]["required_skills"] or result["job_description_insights"]["preferred_skills"]:
        c.section_title("Additional job-fit diagnostics")
        st.caption("These supplement, and never replace, the Job Match score. Education and experience alignment are "
                   "simple heuristic comparisons, not a guarantee of genuine fit.")
        fit = result["job_fit_breakdown"]
        labels = [("Technical skill alignment", "technical_skill_alignment"), ("Keyword alignment", "keyword_alignment"),
                  ("Semantic relevance", "semantic_relevance"), ("Education alignment", "education_alignment"),
                  ("Experience alignment", "experience_alignment")]
        c.html(c.panel(c.bars([(n, fit[k]["score"], fit[k].get("status") or fit[k].get("basis", "")) for n, k in labels])))


def _improvements(resume, result):
    c.section_title("Recommendations")
    c.html(c.panel(c.bullet_list(result["suggestions"])))
    c.section_title("Bullet-point quality")
    st.caption("Suggestions describe what to add. They never invent numbers, tools or achievements.")
    improvements = build_resume_improvements(resume["text"], resume.get("sections"))
    if improvements:
        for old, new in improvements:
            c.html(c.quote(old, "Bullet") + f'<div class="rl-callout" style="margin-bottom:.8rem"><b>How to strengthen it</b><br>{c.e(new)}</div>')
    else:
        c.empty_state("No obvious weak project or work bullets were detected.")


def _jobs(resume, result):
    c.section_title("Role profiles that fit your skills")
    st.caption("Built-in sample role profiles, not live job listings.")
    jobs = recommend_jobs(resume["skills"])
    c.html(c.panel(c.bars([(j["Job Role"], j["Match"], "Needs: " + j["Required Skills"]) for j in jobs])))
    st.button("Open job recommendations", on_click=go_to, args=("Job Recommendations",), key="analysis_to_jobs")
    report = {"resume": resume, "analysis": result, "job_recommendations": jobs}
    st.download_button("Download full JSON report", json.dumps(report, indent=2), "resume_analysis_report.json",
                       "application/json", **c.stretch())
