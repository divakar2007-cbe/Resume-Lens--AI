"""Dashboard, model evaluation and history."""
import altair as alt
import pandas as pd
import streamlit as st

from services.compat import environment_report
from services.database import DatabaseError, clear_history, delete_record, get_history
from services.ml_model import MLModelError, train_and_evaluate
from services.roadmap import build_learning_roadmap
from ui import components as c
from ui.pages import active_resume_context


def _load(user_id):
    try:
        return get_history(user_id)
    except DatabaseError as e:
        st.error(f"Could not load history: {e}")
        return []


def _score(value):
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return score if pd.notna(score) and 0 <= score <= 100 else None


def _analysis_records(history):
    records = []
    for row in history:
        match_score = _score(row.get("Match Score")) if row.get("Has Job Description") is True else None
        ats_score = _score(row.get("ATS Score"))
        if match_score is None and ats_score is None:
            continue
        timestamp = pd.to_datetime(row.get("Analyzed At"), errors="coerce")
        records.append({
            **row,
            "_match_score": match_score,
            "_ats_score": ats_score,
            "_timestamp": None if pd.isna(timestamp) else timestamp,
        })
    return records


# --------------------------------------------------------------------------- dashboard
def render_dashboard(user):
    c.page_header(f"Welcome back, {user['username']}" if user else "Dashboard",
                  "Resume insights and progress from your saved analyses.", "Overview")
    history = _load(user["id"] if user else None)
    records = _analysis_records(history)
    match_scores = [row["_match_score"] for row in records if row["_match_score"] is not None]
    ats_scores = [row["_ats_score"] for row in records if row["_ats_score"] is not None]
    resume, result = active_resume_context()

    c.kpi_row([
        {"label": "Average Job Match", "value": round(sum(match_scores) / len(match_scores)) if match_scores else "—",
         "suffix": "%" if match_scores else "", "hint": f"{len(match_scores)} valid saved score(s)"},
        {"label": "Average ATS Score", "value": round(sum(ats_scores) / len(ats_scores)) if ats_scores else "—",
         "suffix": "%" if ats_scores else "", "hint": "application-defined heuristic"},
        {"label": "Analyses saved", "value": len(records), "hint": "valid saved score records"},
    ])

    latest = max(
        (row for row in records if row["_timestamp"] is not None),
        key=lambda row: row["_timestamp"],
        default=records[0] if records else None,
    )

    c.section_title("Current resume")
    if resume and result:
        has_job_description = bool(result.get("ats_checks", {}).get("Job description supplied"))
        latest_date = st.session_state.get("resume_analyzed_at")
        if not latest_date:
            latest_date = next(
                (row["Analyzed At"] for row in records if row["File"] == resume.get("filename")),
                None,
            )
        c.html(c.panel(c.fields([
            ("Resume", resume.get("filename")),
            ("Candidate", resume.get("name")),
            ("Analysis status", "Available in this session"),
            ("Last analyzed", latest_date),
        ])))
        c.html(c.panel(
            f'<div style="display:flex;gap:1.6rem;justify-content:center;flex-wrap:wrap">'
            f'{c.score_ring(result.get("match_score") if has_job_description else None, "Job match", 112)}'
            f'{c.score_ring(result.get("ats_score"), "ATS compatibility", 112)}</div>'
        ))
        breakdown = result.get("ats_breakdown", {})
        if breakdown:
            c.html(c.panel(c.radar(c.RADAR_LABELS, [
                breakdown[key] for key in (
                    "contact_information", "section_completeness", "skills_coverage",
                    "keyword_coverage", "content_quality",
                )
            ]), "ATS score profile"))
    elif latest:
        if latest.get("Has Job Description") is True:
            analysis_status = "Saved job-match scores; resume text is not stored"
        elif latest.get("Has Job Description") is False:
            analysis_status = "Saved ATS-only analysis; resume text is not stored"
        else:
            analysis_status = "Saved analysis; job-description status is unknown"
        c.html(c.panel(c.fields([
            ("Resume", latest.get("File")),
            ("Candidate", None if latest.get("Candidate") == "Unknown" else latest.get("Candidate")),
            ("Analysis status", analysis_status),
            ("Last analyzed", latest.get("Analyzed At")),
        ])))
        c.html(c.panel(
            f'<div style="display:flex;gap:1.6rem;justify-content:center;flex-wrap:wrap">'
            f'{c.score_ring(latest["_match_score"], "Job match", 112)}'
            f'{c.score_ring(latest["_ats_score"], "ATS compatibility", 112)}</div>'
        ))
    else:
        c.empty_state("No resume analysis is available yet. Analyze a resume to see its details here.")

    c.section_title("Skill insights")
    if resume:
        detected_skills = resume.get("skills") or []
        has_job_description = bool(result and result.get("ats_checks", {}).get("Job description supplied"))
        matched_skills = result.get("matched_skills", []) if has_job_description else []
        missing_skills = result.get("missing_skills", []) if has_job_description else []
        skills_left, skills_right = st.columns(2, gap="large")
        with skills_left:
            c.html(c.panel(c.chips(detected_skills, "accent", empty="No skills detected"), "Detected skills"))
        with skills_right:
            c.html(c.panel(
                c.chips(matched_skills, "good", empty="No job-description comparison")
                + '<div class="rl-kpi-label" style="margin-top:.7rem">Missing for this role</div>'
                + c.chips(missing_skills, "warn", empty="No comparison available"),
                "Role alignment",
            ))
    elif latest:
        c.html(c.panel(
            c.chips([s for s in latest.get("Matched Skills", "").split(", ") if s], "good", empty="None recorded")
            + '<div class="rl-kpi-label" style="margin-top:.7rem">Skill gaps</div>'
            + c.chips([s for s in latest.get("Skill Gaps", "").split(", ") if s], "warn", empty="None recorded"),
            "Latest saved analysis",
        ))
    else:
        c.empty_state("Skill insights appear after a resume has been analyzed.")

    gap_counts = {}
    for row in records:
        for gap in filter(None, (item.strip() for item in str(row.get("Skill Gaps") or "").split(","))):
            gap_counts[gap] = gap_counts.get(gap, 0) + 1
    frequent_gaps = sorted(gap_counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    if frequent_gaps:
        largest = frequent_gaps[0][1]
        c.html(c.panel(c.bars([
            (skill, round(count / largest * 100), f"{count} saved analysis(es)")
            for skill, count in frequent_gaps
        ]), "Frequent historical skill gaps"))

    c.section_title("Score trend")
    dated_records = sorted(
        (row for row in records if row["_timestamp"] is not None),
        key=lambda row: row["_timestamp"],
    )
    if len(dated_records) >= 2:
        trend_rows = []
        for row in dated_records:
            for name, score in (("Job Match", row["_match_score"]), ("ATS Score", row["_ats_score"])):
                if score is not None:
                    trend_rows.append({"Analyzed At": row["_timestamp"], "Series": name, "Score": score})
        if trend_rows:
            trend = pd.DataFrame(trend_rows)
            chart = alt.Chart(trend).mark_line(point=True).encode(
                x=alt.X("Analyzed At:T", title="Analysis date"),
                y=alt.Y("Score:Q", title="Score", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("Series:N", title="Metric"),
                tooltip=[
                    alt.Tooltip("Analyzed At:T", title="Analyzed"),
                    alt.Tooltip("Series:N", title="Metric"),
                    alt.Tooltip("Score:Q", title="Score"),
                ],
            )
            st.altair_chart(chart, **c.stretch_for(st.altair_chart))
        st.caption("Scores are plotted against their saved analysis timestamps, oldest to newest.")
    else:
        c.empty_state("Score trends appear once at least two valid, timestamped analyses are available.")

    c.section_title("Plan your learning")
    st.caption("A read-only learning plan based on identified skill gaps. It does not change Skill Roadmap items or progress.")
    has_job_description = bool(result and result.get("ats_checks", {}).get("Job description supplied"))
    if has_job_description and result.get("skill_gap_priority"):
        learning_plan = build_learning_roadmap(result["skill_gap_priority"])
        for phase in learning_plan["phases"]:
            c.section_title(phase["title"])
            for step in phase["steps"]:
                detail = c.bullet_list(step["what_to_learn"])
                detail += f'<p><b>Practice:</b> {c.e(step["practice_idea"])}</p>'
                if step["resource"]:
                    detail += (f'<p><a href="{c.e(step["resource"]["url"])}" target="_blank" rel="noopener noreferrer">'
                               f'{c.e(step["resource"]["name"])}</a></p>')
                c.html(c.panel(detail, f'{step["skill"]} · {step["priority"]} priority'))
    elif result and has_job_description:
        c.empty_state("No skill gaps were identified in the current analysis.")
    elif result:
        c.empty_state("Add a job description to identify skill gaps and get learning priorities.")
    elif latest and latest.get("Skill Gaps"):
        saved_gaps = [gap for gap in str(latest["Skill Gaps"]).split(", ") if gap]
        c.html(c.panel(c.chips(saved_gaps, "warn"), "Gaps saved from the latest analysis"))
        st.caption("Saved history keeps gap names, but not priority details. Re-analyze a resume with a job description for prioritized learning suggestions.")
    elif latest:
        c.empty_state("No skill gaps were recorded in the latest saved analysis.")
    else:
        c.empty_state("Analyze a resume against a job description to get learning priorities.")


# --------------------------------------------------------------------------- model evaluation
_METRIC_HELP = [("Accuracy", "share of all predictions that were right"),
                ("Precision", "of the resumes predicted to fit, how many really did"),
                ("Recall", "of the resumes that really fit, how many were found"),
                ("F1", "a single number balancing precision and recall")]


def render_model():
    c.page_header("Model evaluation", "How the demonstration job-fit classifier performs, and what your environment can run.", "System")
    c.html(c.callout("Demonstration dataset",
                     "The bundled dataset is tiny and exists to show that the training and evaluation pipeline works. "
                     "These metrics are not evidence of real-world hiring accuracy. Replace it with a large, representative "
                     "labeled dataset before drawing conclusions."))
    if st.button("Train & Evaluate Model", type="primary", key="model_train"):
        with st.spinner("Training model..."):
            try:
                metrics = train_and_evaluate()
            except MLModelError as e:
                metrics = None
                st.error(f"⚠️ Could not train/evaluate the model: {e}")
            except Exception as e:
                metrics = None
                st.error(f"⚠️ Unexpected error while training the model: {e}")
        if metrics:
            if metrics.get("engine_note"):
                st.warning(metrics["engine_note"])
            c.html(c.chip("Engine: " + metrics.get("engine", "scikit-learn"), "accent"))
            c.kpi_row([{"label": "Accuracy", "value": metrics["accuracy"], "suffix": "%"},
                       {"label": "Precision", "value": metrics["precision"], "suffix": "%"},
                       {"label": "Recall", "value": metrics["recall"], "suffix": "%"},
                       {"label": "F1", "value": metrics["f1"], "suffix": "%"}])
            left, right = st.columns(2, gap="large")
            with left:
                c.section_title("Confusion matrix")
                c.html(c.confusion_matrix(metrics["confusion_matrix"]))
            with right:
                c.section_title("How to read these")
                c.html(c.bullet_list([f"{n}: {d}" for n, d in _METRIC_HELP]))
            st.info(metrics["note"])

    c.section_title("Environment check")
    st.caption("Tests real imports, so it also shows components blocked by Windows Application Control or antivirus. "
               "Nothing here needs those policies changed: every blocked component has a built-in fallback or is optional.")
    if st.button("Run environment check", key="model_env"):
        with st.spinner("Checking components..."):
            for item in environment_report():
                tone = "good" if item["ok"] else "warn"
                state = "available" if item["ok"] else "not available"
                c.html(c.panel(f'{c.chip(state, tone)} &nbsp;<b>{c.e(item["component"])}</b>'
                               + ("" if item["ok"] else f'<p class="rl-sub" style="font-size:.86rem">{c.e(item["impact_if_unavailable"])}</p>'
                                                         f'<p class="rl-sub" style="font-size:.75rem;color:var(--rl-faint)">{c.e(item["detail"])}</p>')))


# --------------------------------------------------------------------------- history
def render_history(user):
    c.page_header("Analysis history", "Saved scores and skills only. Resume files and full resume text are never stored.", "System")
    user_id = user["id"] if user else None
    try:
        history = get_history(user_id)
    except DatabaseError as e:
        return st.error(f"⚠️ Could not load analysis history: {e}")
    if not history:
        return c.empty_state("No analyses saved yet.")

    search = st.text_input("Search history", key="history_search", placeholder="Name, file or skill")
    shown = [h for h in history if search.lower() in (h["Candidate"] + h["File"] + h["Matched Skills"] + h["Skill Gaps"]).lower()] if search else history
    if not shown:
        return c.empty_state("Nothing matches that search.")
    c.html(c.timeline([{"title": h["Candidate"], "meta": f"{h['Analyzed At']} · {h['File']}",
                        "detail": f"Job match {h['Match Score']}% · ATS {h['ATS Score']}%"} for h in shown]))

    c.section_title("Open or delete a record")
    for h in shown[:20]:
        with st.expander(f"{h['Candidate']} · {h['Analyzed At']}"):
            c.html(f'<div style="display:flex;gap:1.6rem;flex-wrap:wrap">{c.score_ring(h["Match Score"], "Job match", 104)}'
                   f'{c.score_ring(h["ATS Score"], "ATS compatibility", 104)}</div>')
            c.html('<div class="rl-kpi-label">Matched skills</div>' + c.chips([s for s in h["Matched Skills"].split(", ") if s], "good", empty="None")
                   + '<div class="rl-kpi-label" style="margin-top:.6rem">Skill gaps</div>' + c.chips([s for s in h["Skill Gaps"].split(", ") if s], "bad", empty="None"))
            if st.button("Delete this record", key=f"del_{h['ID']}"):
                try:
                    delete_record(h["ID"], user_id)
                    st.rerun()
                except DatabaseError as e:
                    st.error(f"⚠️ {e}")
    with st.expander("Delete all saved history"):
        st.write("This permanently removes " + ("your" if user else "all") + " saved analyses.")
        confirm = st.checkbox("I understand this cannot be undone", key="history_confirm")
        if st.button("Delete history", disabled=not confirm, key="history_clear"):
            try:
                removed = clear_history(user_id)
                st.success(f"Deleted {removed} saved analyses.")
                st.rerun()
            except DatabaseError as e:
                st.error(f"⚠️ {e}")
