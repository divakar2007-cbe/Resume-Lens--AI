"""Home: product hero and live resume statistics."""
import streamlit as st

from services.database import DatabaseError, get_stats
from ui import components as c
from ui.pages import go_to

def render_home(user):
    resume, result = st.session_state.get("resume"), st.session_state.get("result")
    user_id = user["id"] if user else None
    try:
        stats = get_stats(user_id)
    except DatabaseError:
        stats = {"count": 0, "avg_match": None, "avg_ats": None, "top_gaps": []}

    left, right = st.columns([1.08, 1], gap="large")
    with left:
        c.html(c.hero_copy())
        b1, b2 = st.columns(2)
        b1.button("Analyze My Resume", type="primary", on_click=go_to, args=("Analyze Resume",),
                  **c.stretch(), key="home_analyze")
        b2.button("Talk to Your Resume AI", on_click=go_to, args=("Talk to Resume",),
                  **c.stretch(), key="home_talk")
    with right:
        c.html(c.hero_visual(ats=result["ats_score"] if result else None,
                             skills=resume["skills"] if resume else None))

    c.section_title("At a glance")
    c.kpi_row([
        {"label": "Analyses saved", "value": stats["count"], "hint": "on this device"},
        {"label": "Average ATS compatibility", "value": stats["avg_ats"] if stats["avg_ats"] is not None else "—",
         "suffix": "%" if stats["avg_ats"] is not None else "", "hint": "application-defined heuristic"},
        {"label": "Average job match", "value": stats["avg_match"] if stats["avg_match"] is not None else "—",
         "suffix": "%" if stats["avg_match"] is not None else ""},
        {"label": "Skills in current resume", "value": len(resume["skills"]) if resume else "—",
         "hint": "" if resume else "analyze a resume to see this"},
    ])

    c.html(c.footer())
