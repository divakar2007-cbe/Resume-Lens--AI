"""Shared UI plumbing: navigation structure, sign-in, and the sidebar."""
import streamlit as st

from services import auth
from ui import components as c

NAV_GROUPS = [
    ("WORKSPACE", ["Home", "Dashboard", "Analyze Resume", "Talk to Resume"]),
    ("CAREER TOOLS", ["Resume Builder", "Job Recommendations", "Skill Roadmap", "Mock Interview"]),
    ("RECRUITING", ["Recruiter Workspace", "Compare Versions"]),
    ("SYSTEM", ["Model Evaluation", "History"]),
]
PAGES = [page for _, pages in NAV_GROUPS for page in pages]
# Pages restricted to certain roles when sign-in is enabled.
PAGE_ROLES = {"Recruiter Workspace": {"recruiter", "admin"}}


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
        st.divider()
        if user:
            st.caption(f"Signed in as **{user['username']}** ({user['role']})")
            if st.button("Sign out", key="signout"):
                st.session_state.pop("user", None)
                st.rerun()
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
