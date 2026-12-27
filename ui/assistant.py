"""Talk to Your Resume AI: the conversational workspace."""
from datetime import datetime

import streamlit as st

from services.analyzer import analyze_resume
from services.chat import SUGGESTED_PROMPTS, ResumeChat
from ui import components as c
from ui.job_description import active_job_description
from ui.pages import active_resume_context, go_to, need_analysis, semantic_enabled


def _set_pending(prompt):
    st.session_state["chat_pending"] = prompt
    st.session_state["chat_pending_context_id"] = st.session_state.get("resume_context_id")


def render_assistant():
    resume, result = active_resume_context()
    top, back1, back2 = st.columns([4, 1, 1])
    with top:
        c.page_header("Talk to your resume", "Ask questions and get answers grounded in what your resume actually says.",
                      "Resume assistant")
    back1.button("Dashboard", on_click=go_to, args=("Dashboard",), **c.stretch(), key="chat_back_dash")
    back2.button("Home", on_click=go_to, args=("Home",), **c.stretch(), key="chat_back_home")
    if not resume:
        st.session_state.pop("chat_history", None)
        st.session_state.pop("chat_pending", None)
        st.session_state.pop("chat_pending_context_id", None)
        st.session_state.pop("chat_context_id", None)
        return need_analysis("The resume assistant")

    if st.session_state.get("chat_context_id") != st.session_state.get("resume_context_id"):
        st.session_state["chat_history"] = []
        if (st.session_state.get("chat_pending") is not None and
                st.session_state.get("chat_pending_context_id") != st.session_state["resume_context_id"]):
            st.session_state.pop("chat_pending", None)
            st.session_state.pop("chat_pending_context_id", None)
        st.session_state["chat_context_id"] = st.session_state["resume_context_id"]
    history = st.session_state.setdefault("chat_history", [])
    # Handle new input before drawing so the conversation shows it immediately.
    typed_question = st.chat_input("Ask about your resume")
    pending_question = st.session_state.pop("chat_pending", None)
    st.session_state.pop("chat_pending_context_id", None)
    question = typed_question or pending_question
    if question:
        with st.spinner("Analyzing your resume context..."):
            reply = ResumeChat(resume, result).answer(question, history)
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": reply["answer"], "evidence": reply["evidence"],
                        "grounded": reply["grounded"], "provider": reply.get("provider"),
                        "llm_error": reply.get("llm_error")})

    c.section_title("Suggested questions")
    for row in range(0, len(SUGGESTED_PROMPTS), 2):
        cols = st.columns(2)
        for col, (i, prompt) in zip(cols, enumerate(SUGGESTED_PROMPTS[row:row + 2], start=row)):
            col.button(prompt, key=f"prompt_{i}", on_click=_set_pending, args=(prompt,), **c.stretch())
    c.section_title("Conversation")
    if not history:
        c.empty_state("Pick a suggested question or type your own below. Follow-up questions are welcome.")
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant" and not message.get("grounded", True):
                c.html(c.chip("Not found in your resume", "warn"))
            if message["role"] == "assistant" and message.get("llm_error"):
                st.caption(message["llm_error"])
    if history and st.button("Clear conversation", key="chat_clear"):
        st.session_state["chat_history"] = []
        st.rerun()

    c.section_title("Evidence from your resume")
    latest = next((m for m in reversed(history) if m["role"] == "assistant"), None)
    if latest and latest.get("evidence"):
        c.html("".join(c.quote(ev["text"], ev["section"]) for ev in latest["evidence"]))
    elif latest:
        st.caption("This answer didn't need to quote resume lines, or none were relevant.")
    else:
        st.caption("The resume lines behind each answer appear here.")

    jd_done = bool(result and result["ats_checks"].get("Job description supplied"))
    with st.expander("Check fit for a job description", expanded=not jd_done):
        jd = active_job_description()
        if jd:
            st.caption("Using the active Job Description entered in Resume Analyzer.")
            if st.button("Analyze fit", key="assistant_fit"):
                st.session_state["result"] = analyze_resume(resume, jd, use_semantic=semantic_enabled())
                st.session_state["result_context_id"] = st.session_state["resume_context_id"]
                st.session_state["analysis_job_description"] = jd
                st.session_state["resume_analyzed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                st.success("Done. Ask: \"Am I suitable for this job?\"")
        else:
            st.info("Add a Job Description in Resume Analyzer to compare your resume with a role.")
