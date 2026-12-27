"""Session-local Job Description state synchronized with Resume Analyzer."""
import streamlit as st

ACTIVE_JOB_DESCRIPTION_KEY = "active_job_description"
ACTIVE_JOB_DESCRIPTION_REVISION_KEY = "active_job_description_revision"


def active_job_description():
    return str(st.session_state.get(ACTIVE_JOB_DESCRIPTION_KEY, "") or "")


def active_job_description_revision():
    return int(st.session_state.get(ACTIVE_JOB_DESCRIPTION_REVISION_KEY, 0))


def initialize_active_job_description():
    for key in (
        "active_job_description_draft",
        "active_job_description_editing",
        "active_job_description_clear_pending",
        "active_job_description_notice",
    ):
        st.session_state.pop(key, None)
    if ACTIVE_JOB_DESCRIPTION_KEY not in st.session_state:
        initial = st.session_state.get("resume_jd")
        if initial is None:
            initial = st.session_state.get("jd_text", "")
        st.session_state[ACTIVE_JOB_DESCRIPTION_KEY] = str(initial or "").strip()
    st.session_state.setdefault(ACTIVE_JOB_DESCRIPTION_REVISION_KEY, 0)
    if "resume_jd" not in st.session_state:
        st.session_state["resume_jd"] = active_job_description()


def set_active_job_description(value, sync_analyzer_widget=False):
    description = str(value or "").strip()
    previous = active_job_description()
    st.session_state[ACTIVE_JOB_DESCRIPTION_KEY] = description
    if sync_analyzer_widget:
        st.session_state["resume_jd"] = description
    if description == previous:
        return False

    st.session_state[ACTIVE_JOB_DESCRIPTION_REVISION_KEY] = active_job_description_revision() + 1
    for key in list(st.session_state.keys()):
        if (key in {
                "builder_suggestion_result",
                "builder_suggestion_accepted",
                "builder_suggestion_rejected",
                "builder_suggestion_applied",
                "builder_suggestion_apply_result",
            } or key.startswith("suggestion_decision_")):
            del st.session_state[key]
    return True


def sync_active_job_description_from_analyzer():
    set_active_job_description(st.session_state.get("resume_jd", ""))
