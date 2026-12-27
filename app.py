"""ResumeLens - AI resume intelligence. Run with:  python -m streamlit run app.py

This file only wires things together; the pages live in ``ui/`` and all
analysis logic in ``services/``. Nothing here imports scikit-learn, so the app
starts even where Windows Application Control blocks its compiled modules.
"""
import streamlit as st

from services.config import REQUIRE_LOGIN, setup_logging
from ui.analyze import render_analyze
from ui.assistant import render_assistant
from ui.home import render_home
from ui.pages import PAGES, can_access, clear_user_session_state, render_login, render_sidebar
from ui.recruiting import render_compare, render_recruiter
from ui.system import render_dashboard, render_history, render_model
from ui.theme import apply_theme
from ui.tools import render_builder, render_interview, render_jobs, render_live_jobs, render_roadmap

st.set_page_config(page_title="ResumeLens · AI Resume Intelligence", page_icon="🔍", layout="wide")
setup_logging()
apply_theme()

# Sign-in is required by default; account transitions clear prior private state.
user = st.session_state.get("user") if REQUIRE_LOGIN else None
if REQUIRE_LOGIN:
    if user is None:
        if st.session_state.get("_authenticated_user_id") is not None:
            clear_user_session_state()
    elif st.session_state.get("_authenticated_user_id") != user.get("id"):
        clear_user_session_state(preserve_user=True)
        st.session_state["_authenticated_user_id"] = user["id"]
elif st.session_state.get("user") is not None or st.session_state.get("_authenticated_user_id") is not None:
    clear_user_session_state()

if REQUIRE_LOGIN and user is None:
    render_login()
    st.stop()

render_sidebar(user)

PAGE_RENDERERS = {
    "Home": lambda: render_home(user),
    "Analyze Resume": lambda: render_analyze(user),
    "Talk to Resume": render_assistant,
    "Dashboard": lambda: render_dashboard(user),
    "Resume Builder": render_builder,
    "Job Recommendation": render_jobs,
    "Live Job Recommendation": render_live_jobs,
    "Skill Roadmap": render_roadmap,
    "Mock Interview": render_interview,
    "Recruiter Workspace": render_recruiter,
    "Compare Versions": render_compare,
    "Model Evaluation": render_model,
    "History": lambda: render_history(user),
}
assert set(PAGE_RENDERERS) == set(PAGES), "every navigation entry needs a renderer"

page = st.session_state.get("nav", "Home")
if page not in PAGE_RENDERERS or not can_access(page, user):
    page = "Home"
PAGE_RENDERERS[page]()
