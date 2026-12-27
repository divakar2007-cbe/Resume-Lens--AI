"""Career tools: resume builder, job recommendations, skill roadmap, mock interview."""
import streamlit as st

from services import builder
from services.analyzer import analyze_resume, build_resume_suggestion_records
from services.interview import CATEGORIES, ROLES, evaluate_answer, generate_questions, summarize_session
from services.live_jobs import filter_jobs, match_job, search_live_jobs
from services.recommender import recommend_jobs
from services.roadmap import build_learning_roadmap
from services.jd_analyzer import analyze_job_description
from ui import components as c
from ui.job_description import active_job_description, active_job_description_revision
from ui.pages import active_resume_context, need_analysis, semantic_enabled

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


def _apply_accepted_builder_suggestions(records):
    """Apply accepted suggestions before Streamlit instantiates builder widgets."""
    accepted_ids = set(st.session_state.get("builder_suggestion_accepted", []))
    rejected_ids = set(st.session_state.get("builder_suggestion_rejected", []))
    applied_signatures = set(st.session_state.get("builder_suggestion_applied", []))
    applied = []
    previously_applied = []

    for record in records:
        suggestion_id = record["id"]
        target = record.get("apply_target")
        if (suggestion_id not in accepted_ids or suggestion_id in rejected_ids
                or not record.get("applyable") or target not in _KEYS):
            continue

        signature = (suggestion_id, target, record["apply_value"])
        if signature in applied_signatures:
            previously_applied.append(record["category"])
            continue

        st.session_state[target] = record["apply_value"]
        applied_signatures.add(signature)
        applied.append(record["category"])

    st.session_state["builder_suggestion_applied"] = list(applied_signatures)
    st.session_state["builder_suggestion_apply_result"] = {
        "applied": applied,
        "previously_applied": previously_applied,
    }


def render_builder():
    c.page_header("Resume builder", "Edit on the left, see the formatted resume on the right, then export. "
                  "Only include information that is true.", "Career tools")
    resume, result = active_resume_context()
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
    target_jd = active_job_description()
    st.caption("Suggestions use the active Job Description entered in Resume Analyzer.")
    suggestion_result = result
    if st.button("Analyze suggestions", key="builder_analyze_suggestions"):
        if resume:
            suggestion_result = analyze_resume(resume, target_jd, use_semantic=semantic_enabled())
            st.session_state["builder_suggestion_result"] = suggestion_result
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

    applyable_accepted = [
        record for record in suggestions
        if record["id"] in accepted_ids and record["id"] not in rejected_ids
        and record.get("applyable")
    ]
    if st.button("Apply accepted changes", key="builder_apply_suggestions", type="primary",
                 on_click=_apply_accepted_builder_suggestions, args=(applyable_accepted,)):
        apply_result = st.session_state.get("builder_suggestion_apply_result", {})
        applied = apply_result.get("applied", [])
        if applied:
            st.success("Applied accepted evidence-grounded changes. Review the builder before exporting.")
        elif apply_result.get("previously_applied"):
            st.info("These accepted changes have already been applied.")
        else:
            st.info("No safely applicable changes were accepted. Editorial and missing-information suggestions require manual review.")


# --------------------------------------------------------------------------- jobs
_LIVE_JOB_CACHE_TTL = 900


def _salary_label(job):
    minimum, maximum = job.get("salary_min"), job.get("salary_max")
    if minimum is None and maximum is None:
        return "Not provided"
    currency = job.get("currency") or "Currency not provided"
    if minimum is not None and maximum is not None:
        amount = f"{minimum:,.0f}–{maximum:,.0f}"
    else:
        amount = f"{(minimum if minimum is not None else maximum):,.0f}"
    period = f" / {job['salary_period']}" if job.get("salary_period") else ""
    return f"{currency} {amount}{period}"


def _live_job_card(job):
    score = job.get("match_score")
    score_text = f"{score}% estimated match" if score is not None else "Estimate unavailable"
    confidence = job.get("match_confidence", "Low")
    score_chip = c.chip(score_text, c.tone_for(score) if score is not None else "")
    description = job.get("description") or "The provider did not include a description."
    description = description[:900].rstrip()
    if len(job.get("description") or "") > 900:
        description += "…"

    links = []
    for source in job.get("source_links", []):
        url = source.get("url")
        provider = source.get("provider") or job.get("provider") or "Job source"
        if url:
            links.append(
                f'<a href="{c.e(url)}" target="_blank" rel="noopener noreferrer">'
                f'View original on {c.e(provider)}</a>'
            )
    if not links and job.get("application_url"):
        links.append(
            f'<a href="{c.e(job["application_url"])}" target="_blank" rel="noopener noreferrer">'
            f'View original on {c.e(job.get("provider") or "job source")}</a>'
        )

    metadata = [
        ("Location", job.get("location") or "Not provided"),
        ("Location eligibility", job.get("location_match") or "Not classified"),
        ("Country", job.get("country") or "Not specified"),
        ("Work mode", job.get("work_mode") or "Not specified"),
        ("Employment", job.get("employment_type") or "Not specified"),
        ("Experience", job.get("experience_level") or "Not specified"),
        ("Posted", job.get("posted_date") or "Not provided"),
        ("Salary", _salary_label(job)),
    ]
    metadata_html = "".join(
        f'<p class="rl-sub" style="font-size:.82rem;margin:.25rem 0">'
        f'<b>{c.e(label)}:</b> {c.e(value)}</p>'
        for label, value in metadata
    )
    eligibility = job.get("eligibility_label") or "Eligibility unclear – verify with employer"
    eligibility_evidence = job.get("eligibility_evidence")
    eligibility_html = (
        f'<p class="rl-sub" style="font-size:.82rem;margin:.3rem 0">'
        f'<b>Applicant eligibility:</b> {c.e(eligibility)}'
        f'{(" — Evidence: " + c.e(eligibility_evidence)) if eligibility_evidence else ""}</p>'
    )
    providers = ", ".join(job.get("providers") or [job.get("provider") or ""])
    c.html(c.panel(
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:.8rem">'
        f'<div><h4 style="margin:0">{c.e(job.get("title") or "Untitled role")}</h4>'
        f'<p class="rl-sub" style="margin:.2rem 0">{c.e(job.get("company") or "Company not provided")}</p></div>'
        f'{score_chip}</div>'
        f'{c.bar("Estimated resume compatibility", score, confidence + " confidence")}'
        f'{metadata_html}{eligibility_html}'
        f'<p style="font-size:.86rem">{c.e(description)}</p>'
        f'<div class="rl-kpi-label">Matched skills</div>'
        f'{c.chips(job.get("matched_skills") or [], "good", empty="None identified")}'
        f'<div class="rl-kpi-label" style="margin-top:.5rem">Skills to review</div>'
        f'{c.chips(job.get("missing_skills") or [], "bad", empty="None identified")}'
        f'<p class="rl-sub" style="font-size:.82rem;margin:.7rem 0">'
        f'{c.e(job.get("match_reason") or "")}</p>'
        f'<p class="rl-sub" style="font-size:.82rem;margin:.4rem 0">'
        f'<b>Source:</b> {c.e(providers)}</p>'
        f'<div style="display:flex;gap:.8rem;flex-wrap:wrap">{"".join(links)}</div>'
    ))


def _show_provider_status(providers):
    if not providers:
        return
    c.section_title("Job source status")
    for status in providers:
        name = status.get("provider", "Job source")
        if not status.get("configured", True):
            st.warning(status.get("error") or f"{name} needs configuration.")
        elif status.get("ok"):
            count = len(status.get("jobs", []))
            st.caption(f"{name}: available · {count} listing(s) returned")
        else:
            st.warning(status.get("error") or f"{name} is unavailable right now.")
        if status.get("location_note"):
            st.caption(status["location_note"])


def _job_query_is_stale(result):
    import time

    providers = result.get("providers", [])
    if not providers:
        return True
    now = int(time.time())
    return any(
        now - int(status.get("fetched_at", 0)) >= _LIVE_JOB_CACHE_TTL
        if status.get("ok") or status.get("error_code") == "not_configured"
        else now - int(status.get("fetched_at", 0)) >= 60
        for status in providers
    )


def render_jobs():
    c.page_header(
        "Job Recommendation",
        "Explore the existing resume-based role recommendations and compare your resume with its active target.",
        "Career tools",
    )
    resume, result = active_resume_context()
    if not resume:
        return need_analysis("Job Recommendation")

    c.section_title("AI career matches")
    st.caption(
        "Built-in role-profile estimates based on detected resume skills; "
        "these are not live vacancies or hiring probabilities."
    )
    role_matches = recommend_jobs(resume.get("skills") or [])
    c.html(c.panel(c.bars([
        (row["Job Role"], row["Match"], "Required: " + row["Required Skills"])
        for row in role_matches
    ])))

    target_jd = active_job_description()
    if target_jd and result:
        c.section_title("Active Job Recommendation")
        title = result["job_description_insights"].get("job_title") or "Active Job Description"
        st.caption(f"Using the Job Description entered in Resume Analyzer: {title}")
        c.html(c.panel(
            c.score_ring(result["match_score"], "Resume match")
            + '<div class="rl-kpi-label">Matched skills</div>'
            + c.chips(result["matched_skills"], "good", empty="None detected")
            + '<div class="rl-kpi-label" style="margin-top:.5rem">Skills to review</div>'
            + c.chips(result["missing_skills"], "bad", empty="None detected")
        ))
        if st.button("Recalculate active Job Recommendation", key="jobs_compare"):
            refreshed = analyze_resume(
                resume, target_jd, use_semantic=semantic_enabled()
            )
            st.session_state["result"] = refreshed
            st.session_state["analysis_job_description"] = target_jd
            result = refreshed
            st.success("Recommendation recalculated using the active resume and Job Description.")
    else:
        st.info("Enter a Job Description in Resume Analyzer to calculate a target-specific match.")


def _live_query(keyword, keyword_override, selected_skills, country, region, city,
                include_worldwide_remote, employment_type, experience_level,
                work_mode, minimum_match, sort_by):
    terms = [keyword_override.strip()] if keyword_override.strip() else [keyword]
    terms.extend(str(skill).strip() for skill in selected_skills if str(skill).strip())
    return {
        "keyword": ", ".join(dict.fromkeys(term for term in terms if term)),
        "country": country.strip(),
        "region": region.strip(),
        "city": city.strip(),
        "include_worldwide_remote": bool(include_worldwide_remote),
        "employment_type": "" if employment_type == "All" else employment_type,
        "experience_level": "" if experience_level == "All" else experience_level,
        "work_mode": work_mode,
        "minimum_match": minimum_match,
        "sort_by": sort_by,
        "active_job_description_revision": active_job_description_revision(),
        "resume_context_id": st.session_state.get("resume_context_id"),
    }


def render_live_jobs():
    c.page_header(
        "Live Job Recommendation",
        "Search current provider listings by location, then score each against your active resume and Job Description.",
        "Career tools",
    )
    resume, _ = active_resume_context()
    target_jd = active_job_description()
    if not resume:
        st.info("Upload and analyze your resume in Resume Analyzer before searching live recommendations.")
        return need_analysis("Live Job Recommendation")
    if not target_jd:
        st.info("Enter the Job Description in Resume Analyzer. Live recommendations require the existing active target.")
        return

    target_info = analyze_job_description(target_jd)
    if target_info["job_title"]:
        st.caption(f"Active target: {target_info['job_title']}")
    st.caption(
        "Resume and Job Description are evaluated locally. Providers receive only the optional search terms "
        "and location fields their APIs support; neither resume text nor the full Job Description is sent."
    )
    resume_skills = sorted({
        str(skill).strip() for skill in resume.get("skills", []) if str(skill).strip()
    })
    default_keyword = target_info["job_title"] or ", ".join(
        target_info.get("required_skills", [])[:4]
    )
    with st.form("live_job_search_form"):
        location_cols = st.columns(3)
        country = location_cols[0].text_input(
            "Country",
            key="jobs_live_country",
            placeholder="e.g. India, United Kingdom, Canada",
        )
        region = location_cols[1].text_input(
            "State / Province / Region",
            key="jobs_live_region",
            placeholder="e.g. Tamil Nadu, Ontario, Greater London",
        )
        city = location_cols[2].text_input(
            "City or complete location",
            key="jobs_live_city",
            placeholder="e.g. Chennai or Chennai, Tamil Nadu, India",
        )
        keyword_override = st.text_input(
            "Optional keyword or job title",
            key="jobs_live_keyword",
            placeholder=default_keyword or "e.g. Data Analyst",
        )
        selected_skills = st.multiselect(
            "Optional resume skills to include in provider search",
            resume_skills,
            key="jobs_live_resume_skills",
        )
        filters = st.columns(4)
        employment_type = filters[0].selectbox(
            "Job type",
            ["All", "Internship", "Full-time", "Part-time", "Contract"],
            key="jobs_live_type",
        )
        experience_level = filters[1].selectbox(
            "Experience",
            ["All", "Fresher", "Entry-level", "Junior"],
            key="jobs_live_level",
        )
        work_mode = filters[2].selectbox(
            "Work mode",
            ["All", "Remote", "Hybrid", "On-site"],
            key="jobs_live_mode",
        )
        sort_by = filters[3].selectbox(
            "Sort",
            ["Best resume match", "Newest first"],
            key="jobs_live_sort",
        )
        include_worldwide_remote = st.checkbox(
            "Include genuinely worldwide-remote jobs for this location search",
            value=False,
            key="jobs_live_include_worldwide",
        )
        action_cols = st.columns([1, 1, 2])
        minimum_match = action_cols[0].slider(
            "Minimum resume match (%)",
            0,
            100,
            0,
            key="jobs_live_min",
        )
        search_submitted = action_cols[1].form_submit_button(
            "Search live jobs", type="primary", key="jobs_live_search"
        )
        refresh_submitted = action_cols[2].form_submit_button(
            "Refresh listings", key="jobs_live_refresh"
        )

    query = _live_query(
        default_keyword,
        keyword_override,
        selected_skills,
        country,
        region,
        city,
        include_worldwide_remote,
        employment_type,
        experience_level,
        work_mode,
        minimum_match,
        sort_by,
    )
    saved_query = st.session_state.get("jobs_live_search_query")
    if search_submitted or refresh_submitted:
        with st.spinner("Searching the available job providers..."):
            public_results = search_live_jobs(
                keyword=query["keyword"],
                country=query["country"],
                region=query["region"],
                city=query["city"],
                include_worldwide_remote=query["include_worldwide_remote"],
                employment_type=query["employment_type"],
                experience_level=query["experience_level"],
                force_refresh=refresh_submitted,
            )
        st.session_state["jobs_live_search_query"] = query
        st.session_state["jobs_live_public_results"] = public_results
        saved_query = query

    public_results = st.session_state.get("jobs_live_public_results")
    if saved_query and saved_query != query:
        st.warning("Search inputs changed. Search again to show results for the current location and filters.")
        public_results = None
    elif public_results and saved_query and _job_query_is_stale(public_results):
        st.info("These provider results have expired. Search or refresh to retrieve current listings.")
        public_results = None

    if public_results and saved_query == query:
        _show_provider_status(public_results.get("providers", []))
        rows = []
        for listing in public_results.get("jobs", []):
            row = dict(listing)
            row.update(match_job(
                resume,
                listing,
                target_job_description=target_jd,
                preferred_location=query["country"],
            ))
            rows.append(row)
        rows = filter_jobs(
            rows,
            employment_type=query["employment_type"] or "All",
            experience_level=query["experience_level"] or "All",
            work_mode=query["work_mode"],
            keyword=query["keyword"],
            minimum_match=query["minimum_match"],
            sort_by=query["sort_by"],
        )
        if rows:
            st.caption(
                f"Showing all {len(rows)} available listing(s) meeting the "
                f"{query['minimum_match']}% minimum match threshold."
            )
            for start in range(0, len(rows), 2):
                columns = st.columns(2, gap="medium")
                for column, job in zip(columns, rows[start:start + 2]):
                    with column:
                        _live_job_card(job)
        else:
            providers = public_results.get("providers", [])
            if not any(provider.get("ok") for provider in providers):
                c.empty_state(
                    "No providers returned listings. Check each provider's status above and try again later."
                )
            else:
                c.empty_state(
                    "No available jobs match this location and minimum resume-match threshold. "
                    "Try a nearby region, another provider-supported country, or a lower threshold."
                )
    elif not saved_query:
        c.empty_state("Choose a location and threshold, then select Search live jobs.")


# --------------------------------------------------------------------------- roadmap
def render_roadmap():
    c.page_header("Skill roadmap", "A learning plan for the skills your target job asks for and your resume doesn't show yet.",
                  "Career tools")
    _, result = active_resume_context()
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
    resume, _ = active_resume_context()
    resume = resume or {}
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
