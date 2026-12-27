"""Shared UI plumbing: navigation structure, sign-in, and the sidebar."""
import streamlit as st

from services import auth
from services.analyzer import analyze_resume
from ui import components as c
from ui.job_description import active_job_description, initialize_active_job_description

NAV_GROUPS = [
    ("WORKSPACE", ["Home", "Dashboard", "Analyze Resume", "Talk to Resume"]),
    ("CAREER TOOLS", ["Resume Builder", "Skill Roadmap", "Mock Interview"]),
    ("RECRUITING", ["Recruiter Workspace", "Compare Versions"]),
    ("SYSTEM", ["Model Evaluation", "History"]),
]
JOB_RECOMMENDATION_PAGES = ["Job Recommendation", "Live Job Recommendation"]
PAGES = [page for _, pages in NAV_GROUPS for page in pages] + JOB_RECOMMENDATION_PAGES
# Pages restricted to certain roles when sign-in is enabled.
PAGE_ROLES = {"Recruiter Workspace": {"recruiter", "admin"}}
SAFE_PREFERENCES = {"nav", "theme", "light_theme", "use_semantic"}
RESUME_CONTEXT_KEYS = {
    "resume", "result", "resume_context_id", "result_context_id", "resume_analyzed_at",
    "jd_text", "resume_jd", "assistant_jd", "analysis_job_description", "chat_history", "chat_pending",
    "chat_pending_context_id", "chat_context_id",
    "builder_data", "builder_suggestion_result", "builder_suggestion_accepted",
    "builder_suggestion_rejected", "builder_suggestion_jd", "interview",
    "jobs_live_cache", "jobs_live_role", "jobs_live_location", "jobs_live_employment",
    "jobs_live_experience", "jobs_live_min", "jobs_jd",
}
RESUME_CONTEXT_PREFIXES = (
    "b_", "ans_", "iv_", "assistant_", "builder_", "suggestion_decision_", "jobs_live_",
)


def clear_user_session_state(preserve_user=False):
    """Clear private/session data while retaining safe display preferences."""
    keep = SAFE_PREFERENCES | ({"user"} if preserve_user else set())
    for key in list(st.session_state.keys()):
        if key not in keep:
            del st.session_state[key]


def clear_resume_session_state(preserve_widget_keys=()):
    """Invalidate all state derived from the active resume and its analysis."""
    for key in list(st.session_state.keys()):
        if key not in preserve_widget_keys and (
                key in RESUME_CONTEXT_KEYS or key.startswith(RESUME_CONTEXT_PREFIXES)):
            del st.session_state[key]


def active_resume_context():
    """Return a resume and analysis only when both share the active context ID."""
    resume = st.session_state.get("resume")
    result = st.session_state.get("result")
    context_id = st.session_state.get("resume_context_id")
    if not isinstance(resume, dict) or not isinstance(result, dict) or not context_id:
        return None, None
    if st.session_state.get("result_context_id") != context_id:
        return None, None
    description = active_job_description()
    if st.session_state.get("analysis_job_description") != description:
        result = analyze_resume(resume, description, use_semantic=semantic_enabled())
        st.session_state["result"] = result
        st.session_state["analysis_job_description"] = description
    return resume, result


def go_to(page):
    """Button callback: switch page. Runs before the script reruns."""
    st.session_state["nav"] = page


def can_access(page, user):
    """With sign-in disabled (user is None) everything is available."""
    allowed = PAGE_ROLES.get(page)
    return allowed is None or user is None or user["role"] in allowed


def semantic_enabled():
    return bool(st.session_state.get("use_semantic", False))


def need_analysis(what):
    """Empty state for pages that depend on an analyzed resume."""
    c.empty_state(f"{c.e(what)} needs an analyzed resume. Upload one in <b>Analyze Resume</b> first.")
    st.button("Go to Analyze Resume", on_click=go_to, args=("Analyze Resume",), type="primary", key=f"need_{what}")


def render_login():
    c.html(c.brand())
    c.page_header("Sign in", "Sign in to continue to ResumeLens", "Welcome")
    sign_in, create = st.tabs(["Sign in", "Create account"])
    with sign_in:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            try:
                user = auth.authenticate(username, password)
            except auth.AuthError as e:
                st.error(str(e))
                user = None
            if user:
                st.session_state["user"] = user
                st.rerun()
            elif user is None:
                st.error("Incorrect username or password.")
    with create:
        with st.form("register_form"):
            new_user = st.text_input("Choose a username")
            new_pass = st.text_input("Choose a password (8+ characters)", type="password")
            role = st.selectbox("I am a", ["user", "recruiter"],
                                format_func=lambda r: "Candidate" if r == "user" else "Recruiter")
            created = st.form_submit_button("Create account")
        if created:
            try:
                auth.register_user(new_user, new_pass, role)
                st.success("Account created. You can sign in now.")
            except auth.AuthError as e:
                st.error(str(e))


def render_sidebar(user):
    """Brand, grouped navigation (buttons), account and settings."""
    initialize_active_job_description()
    with st.sidebar:
        c.html(c.brand())
        current = st.session_state.get("nav", "Home")
        for group, pages in NAV_GROUPS:
            visible = [p for p in pages if can_access(p, user)]
            if not visible:
                continue
            c.html(f'<div class="rl-navlabel">{c.e(group)}</div>')
            for page in visible:
                st.button(page, key=f"nav_{page}", on_click=go_to, args=(page,), **c.stretch(),
                          type="primary" if page == current else "secondary")
            if group == "CAREER TOOLS":
                with st.expander(
                    "Job Recommendation",
                    expanded=current in JOB_RECOMMENDATION_PAGES,
                ):
                    for page in JOB_RECOMMENDATION_PAGES:
                        st.button(
                            page,
                            key=f"nav_{page}",
                            on_click=go_to,
                            args=(page,),
                            **c.stretch(),
                            type="primary" if page == current else "secondary",
                        )
        st.divider()
        if user:
            st.caption(f"Signed in as **{user['username']}** ({user['role']})")
            st.button("Sign out", key="signout", on_click=clear_user_session_state)
        st.checkbox("Use semantic AI matching", value=False, key="use_semantic")
        st.caption("Semantic mode uses Sentence Transformers when installed; otherwise the app stays fully usable with TF-IDF.")
        light_theme = st.checkbox(
            "Light theme",
            value=st.session_state.get("theme", "dark") == "light",
            key="light_theme",
        )
        selected_theme = "light" if light_theme else "dark"
        if selected_theme != st.session_state.get("theme"):
            st.session_state["theme"] = selected_theme
            st.query_params["theme"] = selected_theme
            st.rerun()
        with st.expander("Methodology & limitations"):
            st.markdown(
                "- The **ATS Compatibility Score** is an application-defined heuristic, not an official score from any ATS vendor.\n"
                "- **Skill extraction** is taxonomy-based, not a trained NLP model; unusual phrasing may be missed.\n"
                "- **Semantic matching** is embedding similarity, not a judgment of qualification.\n"
                "- **Job description extraction** is rule-based; undetected fields show as unknown, never guessed.\n"
                "- **The resume assistant is retrieval-based, not a generative model.** It only reports what your resume contains.\n"
                "- Results **assist** a candidate or recruiter; they must not make a hiring decision on their own.\n"
                "- The system never invents skills, achievements, numbers or experience."
            )
