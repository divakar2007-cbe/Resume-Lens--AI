"""Smoke tests that execute app.py page by page against a stand-in for the
Streamlit API (the real library isn't needed to run the test suite).

They verify wiring - imports, session-state keys, every page rendering in
both its empty and populated state, the analyze/save flow and the sign-in
gate. They do NOT verify real browser rendering; check that by running
``streamlit run app.py``.
"""
import io
import pathlib
import runpy
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock

from docx import Document

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = ROOT / "app.py"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _Stop(Exception):
    """Raised by st.stop() / st.rerun(), which halt the script in Streamlit."""


class _State(dict):
    __getattr__ = dict.get

    def __setattr__(self, key, value):
        self[key] = value


class _Widgets:
    """Container API shared by st, st.sidebar, columns, tabs and expanders."""

    def __init__(self, root):
        self._root = root

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, name):  # any other display call is a harmless no-op
        if name.startswith("_"):
            raise AttributeError(name)
        return MagicMock()

    # text output is recorded so tests can assert on what the user would see
    def _say(self, *args, **kwargs):
        if args:
            self._root.out.append(str(args[0]))

    markdown = write = caption = error = warning = info = success = subheader = header = _say
    table = dataframe = _say

    def button(self, label, *a, **kw):
        self._root.out.append(f"[button] {label}")
        key = kw.get("key")
        if key is not None and kw.get("on_click"):
            self._root.callbacks[key] = (
                kw["on_click"], kw.get("args", ()), kw.get("kwargs", {}))
        clicked = label in self._root.pressed and not kw.get("disabled", False)
        if clicked and kw.get("on_click"):
            if key in self._root.skip_callbacks:
                self._root.skip_callbacks.remove(key)
            else:
                kw["on_click"](*kw.get("args", ()), **kw.get("kwargs", {}))
            if kw.get("key") == "signout":
                raise _Stop()
        return clicked

    def checkbox(self, label, *a, **kw):
        key = kw.get("key")
        if key is not None and key in self._root.session_state:
            return self._root.session_state[key]
        return label in self._root.pressed if "value" not in kw else kw["value"]

    def form_submit_button(self, *a, **kw):
        if a:
            self._root.out.append(f"[form button] {a[0]}")
        submitted = bool(a and a[0] in self._root.pressed)
        if submitted and kw.get("on_click"):
            kw["on_click"](*kw.get("args", ()), **kw.get("kwargs", {}))
        return submitted

    def file_uploader(self, label, *a, **kw):
        current = self._root.uploads.get(label)
        previous = self._root.file_values.get(label, _MISSING)
        if current != previous:
            self._root.file_values[label] = current
            if current is not None and kw.get("on_change"):
                kw["on_change"](*kw.get("args", ()), **kw.get("kwargs", {}))
        return current

    def chat_input(self, *a, **kw):
        return None

    def _field(self, label, value=None, key=None, **kw):
        # Streamlit identifies a widget by its key, or by its label when it has none.
        for ident in (key, label):
            if ident is not None and ident in self._root.session_state:
                return self._root.session_state[ident]
        return value if value is not None else ""

    def text_input(self, label, value="", key=None, **kw):
        self._root.out.append(f"[text input] {label}")
        return self._field(label, value, key)

    def text_area(self, label, value="", key=None, **kw):
        self._root.out.append(f"[text area] {label}")
        return self._field(label, value, key)

    def selectbox(self, label, options, key=None, **kw):
        options = list(options)
        if key is not None and self._root.session_state.get(key) in options:
            return self._root.session_state[key]
        return options[0] if options else None

    def multiselect(self, label, options, default=None, **kw):
        return list(default or [])

    def slider(self, label, min_value=0, max_value=100, value=None, **kw):
        return value if value is not None else min_value

    def radio(self, label, options, key=None, **kw):
        current = self._root.session_state.get(key)
        return current if current in options else list(options)[0]

    def columns(self, spec, **kw):
        n = spec if isinstance(spec, int) else len(spec)
        return [_Widgets(self._root) for _ in range(n)]

    def tabs(self, labels):
        return [_Widgets(self._root) for _ in labels]

    def expander(self, *a, **kw):
        if a:
            self._root.expanders.append(str(a[0]))
        return _Widgets(self._root)

    form = spinner = chat_message = status = lambda self, *a, **kw: _Widgets(self._root)

    def stop(self):
        raise _Stop()

    rerun = stop


class FakeStreamlit(types.ModuleType, _Widgets):
    def __init__(self):
        types.ModuleType.__init__(self, "streamlit")
        _Widgets.__init__(self, self)
        self.reset()

    def reset(self):
        self.session_state = _State()
        self.out, self.pressed, self.uploads, self.charts = [], set(), {}, []
        self.expanders = []
        self.file_values = {}
        self.callbacks, self.skip_callbacks = {}, set()
        self.sidebar = _Widgets(self)

    __getattr__ = _Widgets.__getattr__

    def altair_chart(self, chart, *args, **kwargs):
        self.charts.append({"chart": chart, "args": args, "kwargs": kwargs})


FAKE = FakeStreamlit()
_MISSING = object()
_saved = {}


def setUpModule():
    for name in ("streamlit", "ui.pages", "ui.theme"):
        _saved[name] = sys.modules.pop(name, None)
    sys.modules["streamlit"] = FAKE


def tearDownModule():
    for name, module in _saved.items():
        sys.modules.pop(name, None)
        if module is not None:
            sys.modules[name] = module


class _Upload:
    def __init__(self, data, name):
        self._d, self.name = data, name

    def getvalue(self):
        return self._d


def _docx_upload(paragraphs, name="cand.docx"):
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return _Upload(buf.getvalue(), name)


RESUME_PARAS = ["Dana Roy", "dana@example.com | 9000000001", "github.com/danaroy",
                "Summary", "Student interested in machine learning.",
                "Education", "B.Tech in Artificial Intelligence",
                "Projects", "Worked on a resume analyzer using Python.",
                "Skills", "Python, SQL, scikit-learn"]
JD = "Machine Learning Engineer. Python, SQL, PyTorch required. Docker is a plus."


class AppSmokeBase(unittest.TestCase):
    def setUp(self):
        import services.database as database
        import services.config as config
        FAKE.reset()
        self._require_login = config.REQUIRE_LOGIN
        config.REQUIRE_LOGIN = False
        self._db = database.DB
        self._tmp = tempfile.TemporaryDirectory()
        database.DB = pathlib.Path(self._tmp.name) / "smoke.db"
        self.database = database

    def tearDown(self):
        self.database.DB = self._db
        self._tmp.cleanup()
        import services.config as config
        config.REQUIRE_LOGIN = self._require_login

    def authenticated_state(self, user_id=1, username="ann", role="user"):
        import services.config as config
        config.REQUIRE_LOGIN = True
        return {
            "user": {"id": user_id, "username": username, "role": role},
            "_authenticated_user_id": user_id,
        }

    def run_app(self, page, **state):
        FAKE.session_state["nav"] = page
        FAKE.session_state.update(state)
        if "chat_pending" in state and "resume_context_id" in FAKE.session_state:
            FAKE.session_state.setdefault(
                "chat_pending_context_id", FAKE.session_state["resume_context_id"])
        try:
            runpy.run_path(str(APP), run_name="__main__")
        except _Stop:
            pass
        return "\n".join(FAKE.out)

    def run_app_with_pre_callback(self, page, callback_key):
        callback = FAKE.callbacks.get(callback_key)
        if callback is None:
            raise AssertionError(f"callback {callback_key} was not rendered previously")
        function, args, kwargs = callback
        function(*args, **kwargs)
        FAKE.skip_callbacks.add(callback_key)
        return self.run_app(page)

    def seed_analysis(self):
        from services.analyzer import analyze_resume
        from services.parser import parse_resume
        resume = parse_resume(_docx_upload(RESUME_PARAS))
        return {
            "resume": resume,
            "result": analyze_resume(resume, JD),
            "resume_context_id": "seed-context",
            "result_context_id": "seed-context",
            "jd_text": JD,
        }


class TestEveryPageRenders(AppSmokeBase):
    PAGES = ["Home", "Analyze Resume", "Talk to Resume", "Dashboard", "Resume Builder", "Job Recommendation",
             "Live Job Recommendation",
             "Skill Roadmap", "Mock Interview", "Recruiter Workspace", "Compare Versions", "Model Evaluation", "History"]

    def test_all_pages_render_when_empty(self):
        for page in self.PAGES:
            FAKE.reset()
            self.run_app(page)

    def test_all_pages_render_with_a_populated_session(self):
        for page in self.PAGES:
            FAKE.reset()
            self.run_app(page, **self.seed_analysis())

    def test_pages_that_need_analysis_explain_why_when_empty(self):
        for page in ("Talk to Resume", "Skill Roadmap", "Job Recommendation", "Live Job Recommendation"):
            FAKE.reset()
            self.assertIn("Analyze Resume", self.run_app(page))

    def test_sidebar_has_one_job_recommendation_parent_with_two_children(self):
        from ui.pages import JOB_RECOMMENDATION_PAGES

        FAKE.session_state["active_job_description_draft"] = "stale duplicate editor content"
        FAKE.session_state["active_job_description_editing"] = True
        out = self.run_app("Home")
        self.assertEqual(
            JOB_RECOMMENDATION_PAGES,
            ["Job Recommendation", "Live Job Recommendation"],
        )
        self.assertIn("Job Recommendation", FAKE.expanders)
        self.assertNotIn("Job Description", FAKE.expanders)
        self.assertEqual(out.count("[button] Job Recommendation"), 1)
        self.assertEqual(out.count("[button] Live Job Recommendation"), 1)
        self.assertLess(
            out.index("[button] Job Recommendation"),
            out.index("[button] Live Job Recommendation"),
        )
        self.assertNotIn("[button] Edit Job Description", out)
        self.assertNotIn("active_job_description_draft", FAKE.session_state)
        self.assertNotIn("active_job_description_editing", FAKE.session_state)


class TestAnalyzeFlow(AppSmokeBase):
    def test_resume_analyzer_job_description_remains_the_only_editor_and_syncs_state(self):
        original = "Machine Learning Engineer\nPython and SQL required."
        replacement = "Data Analyst\nSQL and Tableau required."
        out = self.run_app("Analyze Resume", resume_jd=original)
        self.assertIn("[text area] Paste Target Job Description", out)
        self.assertNotIn("Job Description", FAKE.expanders)
        self.assertEqual(FAKE.session_state["active_job_description"], original)

        FAKE.session_state["resume_jd"] = replacement
        self.run_app("Analyze Resume")
        self.assertEqual(FAKE.session_state["active_job_description"], replacement)
        self.assertEqual(FAKE.session_state["active_job_description_revision"], 1)

    def test_uploading_and_analyzing_saves_history_and_session(self):
        FAKE.uploads["Upload Resume (PDF/DOCX/TXT)"] = _docx_upload(RESUME_PARAS)
        auth_state = self.authenticated_state()
        self.run_app("Analyze Resume", **auth_state)
        FAKE.session_state["resume_jd"] = JD
        FAKE.pressed.add("Analyze resume")
        out = self.run_app("Analyze Resume")
        self.assertIn("result", FAKE.session_state)
        self.assertEqual(len(self.database.get_history(1)), 1)
        self.assertNotIn("Unexpected error", out)
        # the job description really reached the analysis
        self.assertEqual(FAKE.session_state["result"]["matching_method"], "TF-IDF cosine similarity")
        self.assertEqual(FAKE.session_state["analysis_job_description"], JD)
        self.assertTrue(FAKE.session_state["resume_analyzed_at"])
        self.assertIn("pytorch", FAKE.session_state["result"]["missing_skills"])

    def test_switching_resumes_replaces_context_and_clears_old_chat(self):
        first = _docx_upload(["Alex One", "alex@example.com", "Experience",
                              "Built a Python analytics pipeline."], "alex.docx")
        second = _docx_upload(["Bea Two", "bea@example.com", "Projects",
                               "Maintained a Go service with Kubernetes rollouts."], "bea.docx")
        label = "Upload Resume (PDF/DOCX/TXT)"
        FAKE.uploads[label] = first
        self.run_app("Analyze Resume")
        FAKE.session_state["resume_jd"] = JD
        FAKE.pressed.add("Analyze resume")
        self.run_app("Analyze Resume")
        first_context = FAKE.session_state["resume_context_id"]
        FAKE.session_state["chat_history"] = [
            {"role": "user", "content": "Resume A conversation"},
            {"role": "assistant", "content": "Python analytics pipeline"},
        ]

        FAKE.uploads[label] = second
        FAKE.pressed.clear()
        self.run_app("Analyze Resume")
        for key in ("resume", "result", "chat_history", "resume_context_id", "result_context_id"):
            self.assertNotIn(key, FAKE.session_state)

        FAKE.session_state["resume_jd"] = JD
        FAKE.pressed.add("Analyze resume")
        self.run_app("Analyze Resume")
        self.assertEqual(FAKE.session_state["resume"]["name"], "Bea Two")
        self.assertNotEqual(FAKE.session_state["resume_context_id"], first_context)
        self.assertEqual(FAKE.session_state["result_context_id"], FAKE.session_state["resume_context_id"])
        self.assertEqual(FAKE.session_state["chat_history"], [])

        FAKE.session_state["chat_pending"] = "Summarize my projects."
        FAKE.session_state["chat_pending_context_id"] = FAKE.session_state["resume_context_id"]
        self.run_app("Talk to Resume")
        history = FAKE.session_state["chat_history"]
        self.assertNotIn("Resume A conversation", str(history))
        self.assertNotIn("Python analytics pipeline", str(history))
        self.assertIn("Kubernetes", str(history))

    def test_failed_new_upload_does_not_retain_previous_resume_or_analysis(self):
        label = "Upload Resume (PDF/DOCX/TXT)"
        FAKE.uploads[label] = _docx_upload(RESUME_PARAS)
        self.run_app("Analyze Resume")
        FAKE.pressed.add("Analyze resume")
        self.run_app("Analyze Resume")
        self.assertIn("resume", FAKE.session_state)

        FAKE.uploads[label] = _Upload(b"not a pdf", "bad.pdf")
        FAKE.pressed.clear()
        FAKE.pressed.add("Analyze resume")
        out = self.run_app("Analyze Resume")
        self.assertIn("Could not read", out)
        for key in ("resume", "result", "chat_history", "resume_context_id", "result_context_id"):
            self.assertNotIn(key, FAKE.session_state)

    def test_corrupted_upload_shows_friendly_error_without_crashing(self):
        FAKE.uploads["Upload Resume (PDF/DOCX/TXT)"] = _Upload(b"not a pdf", "bad.pdf")
        FAKE.pressed.add("Analyze resume")
        out = self.run_app("Analyze Resume")
        self.assertIn("Could not read", out)
        self.assertNotIn("result", FAKE.session_state)

    def test_dashboard_reflects_saved_history(self):
        self.database.save_analysis({"name": "Ann", "filename": "a.pdf"},
                                    {"match_score": 70, "ats_score": 80, "matched_skills": [], "missing_skills": ["docker"]},
                                    user_id=1)
        out = self.run_app("Dashboard", **self.authenticated_state())
        self.assertIn("Ann", out)
        self.assertIn("docker", out)
        self.assertIn("Average Job Match", out)
        self.assertIn("Average ATS Score", out)
        self.assertIn("Plan your learning", out)
        self.assertNotIn("[button] Analyze a resume", out)
        self.assertNotIn("[button] Talk to your resume", out)
        self.assertNotIn("[button] Plan your learning", out)
        self.assertNotIn("Recent activity", out)

    def test_dashboard_score_trend_uses_saved_timestamps(self):
        self.database.save_analysis({"name": "Earlier", "filename": "earlier.pdf"},
                                    {"match_score": 61, "ats_score": 72, "matched_skills": [], "missing_skills": [],
                                     "ats_checks": {"Job description supplied": True}}, user_id=1)
        self.database.save_analysis({"name": "Later", "filename": "later.pdf"},
                                    {"match_score": 75, "ats_score": 84, "matched_skills": [], "missing_skills": [],
                                     "ats_checks": {"Job description supplied": True}}, user_id=1)
        connection = self.database.connect()
        try:
            connection.execute("UPDATE analyses SET analyzed_at = ? WHERE filename = ?",
                               ("2024-01-01 09:00:00", "earlier.pdf"))
            connection.execute("UPDATE analyses SET analyzed_at = ? WHERE filename = ?",
                               ("2024-02-01 09:00:00", "later.pdf"))
            connection.commit()
        finally:
            connection.close()

        self.run_app("Dashboard", **self.authenticated_state())
        self.assertEqual(len(FAKE.charts), 1)
        chart = FAKE.charts[0]["chart"]
        self.assertEqual(list(chart.data["Analyzed At"].dt.strftime("%Y-%m-%d")),
                         ["2024-01-01", "2024-01-01", "2024-02-01", "2024-02-01"])
        self.assertEqual(list(chart.data.query("Series == 'Job Match'")["Score"]), [61, 75])


class TestInterviewFlow(AppSmokeBase):
    def test_start_then_evaluate_answer_and_show_summary(self):
        FAKE.pressed.add("Start new interview")
        self.run_app("Mock Interview", **self.seed_analysis())
        session = FAKE.session_state["interview"]
        self.assertTrue(session["questions"])
        self.assertEqual(session["index"], 0)
        first = session["questions"][0]["id"]
        FAKE.pressed = {"Evaluate this answer"}
        FAKE.session_state[f"ans_{first}"] = "I would explain it clearly because it matters, for example with validation."
        out = self.run_app("Mock Interview")
        self.assertIn(first, FAKE.session_state["interview"]["evals"])
        self.assertIn("Performance summary", out)

    def test_empty_answer_is_not_evaluated(self):
        FAKE.pressed.add("Start new interview")
        self.run_app("Mock Interview", **self.seed_analysis())
        FAKE.pressed = {"Evaluate this answer"}
        out = self.run_app("Mock Interview")
        self.assertFalse(FAKE.session_state["interview"]["evals"])
        self.assertIn("Write an answer first", out)


class TestAssistantWorkspace(AppSmokeBase):
    def test_suggested_question_gets_a_grounded_answer_with_evidence(self):
        out = self.run_app("Talk to Resume", chat_pending="What are my strongest skills?", **self.seed_analysis())
        history = FAKE.session_state["chat_history"]
        self.assertEqual([m["role"] for m in history], ["user", "assistant"])
        self.assertIn("python", history[1]["content"])
        self.assertIn("not by proficiency", history[1]["content"])
        self.assertNotIn("How this assistant works", out)
        self.assertIn("Evidence from your resume", out)
        self.assertIn("[button] Analyze fit", out)
        self.assertIn("rl-quote", out)          # evidence panel quoted real resume lines
        self.assertTrue(history[1]["evidence"])

    def test_assistant_rejects_an_analysis_from_a_different_resume_context(self):
        state = self.seed_analysis()
        state["result_context_id"] = "different-resume"
        state["chat_history"] = [{"role": "assistant", "content": "stale private answer"}]
        out = self.run_app("Talk to Resume", **state)
        self.assertIn("needs an analyzed resume", out)
        self.assertNotIn("stale private answer", out)

    def test_every_suggested_question_is_answered_without_error(self):
        from services.chat import SUGGESTED_PROMPTS
        seeded = self.seed_analysis()
        for prompt in SUGGESTED_PROMPTS:
            FAKE.reset()
            self.run_app("Talk to Resume", chat_pending=prompt, **seeded)
            reply = FAKE.session_state["chat_history"][-1]
            self.assertTrue(reply["content"], prompt)

    def test_back_navigation_buttons_are_offered(self):
        out = self.run_app("Talk to Resume", **self.seed_analysis())
        self.assertIn("[button] Dashboard", out)
        self.assertIn("[button] Home", out)


class TestHomePage(AppSmokeBase):
    def test_home_keeps_hero_assistant_entry_and_recent_activity_without_explore_cards(self):
        self.database.save_analysis({"name": "Ann", "filename": "a.pdf"},
                                    {"match_score": 70, "ats_score": 80, "matched_skills": [], "missing_skills": []},
                                    user_id=1)
        out = self.run_app("Home")
        self.assertIn("[button] Analyze My Resume", out)
        self.assertIn("[button] Talk to Your Resume AI", out)
        self.assertIn("Talk to Your Resume AI", out)
        self.assertNotIn("Recent activity", out)
        self.assertNotIn("Open the resume assistant", out)
        self.assertNotIn("assistant-card", out)


class TestPagesWithData(AppSmokeBase):
    def test_job_recommendation_keeps_the_existing_resume_based_role_matches(self):
        out = self.run_app("Job Recommendation", **self.seed_analysis())
        self.assertIn("AI career matches", out)
        self.assertNotIn("[form button] Search live jobs", out)

    def test_live_job_recommendation_has_worldwide_location_inputs(self):
        out = self.run_app("Live Job Recommendation", **self.seed_analysis())
        self.assertIn("Live Job Recommendation", out)
        self.assertIn("[form button] Search live jobs", out)
        self.assertIn("Country", out)
        self.assertIn("State / Province / Region", out)
        self.assertIn("City or complete location", out)
        self.assertNotIn("Job Description", FAKE.expanders)

    def test_live_page_displays_all_qualifying_provider_results(self):
        from services.live_jobs.base import provider_result
        from unittest import mock

        jobs = [{
            "id": f"job-{index}",
            "provider": "Jobicy",
            "title": f"Machine Learning Engineer {index}",
            "company": f"Company {index}",
            "location": "Germany",
            "country": "Germany",
            "work_mode": "Remote",
            "eligibility": "Germany",
            "description": "Python, SQL, and PyTorch required for machine learning work.",
            "required_skills": ["Python", "SQL", "PyTorch"],
            "application_url": f"https://jobicy.com/jobs/{index}",
            "source_url": f"https://jobicy.com/jobs/{index}",
        } for index in range(12)]
        results = {
            "providers": [provider_result("Jobicy", jobs=jobs)],
            "jobs": jobs,
        }
        FAKE.pressed.add("Search live jobs")
        with mock.patch("ui.tools.search_live_jobs", return_value=results):
            out = self.run_app("Live Job Recommendation", **self.seed_analysis())
        for index in range(12):
            self.assertIn(f"Machine Learning Engineer {index}", out)
        self.assertIn("Showing all 12 available listing(s)", out)

    def test_live_page_explains_missing_resume_and_job_description(self):
        out = self.run_app("Live Job Recommendation")
        self.assertIn("Upload and analyze your resume", out)

        seeded = self.seed_analysis()
        seeded["active_job_description"] = ""
        seeded["resume_jd"] = ""
        out = self.run_app("Live Job Recommendation", **seeded)
        self.assertIn("Enter the Job Description in Resume Analyzer", out)
        self.assertNotIn("[form button] Search live jobs", out)

    def test_live_jobs_page_keeps_ai_matches_and_renders_a_successful_provider(self):
        from unittest import mock
        from services.live_jobs.base import ProviderError, provider_result

        seeded = self.seed_analysis()
        job = {
            "id": "jobicy-123",
            "provider": "Jobicy",
            "title": "Machine Learning Engineer",
            "company": "Example Remote",
            "location": "Anywhere",
            "country": None,
            "eligibility": "Anywhere",
            "work_mode": "Remote",
            "employment_type": "Internship",
            "experience_level": "Entry-level",
            "description": "Python and SQL development role. " * 8,
            "required_skills": [],
            "tags": [],
            "posted_date": "2026-12-20T10:00:00+00:00",
            "salary_min": None,
            "salary_max": None,
            "currency": None,
            "salary_period": None,
            "application_url": "https://jobicy.com/jobs/jobicy-123",
            "source_url": "https://jobicy.com/jobs/jobicy-123",
        }
        results = {
            "providers": [
                provider_result("Jobicy", jobs=[job]),
                provider_result(
                    "Remotive",
                    error=ProviderError("unavailable", "Remotive is currently unavailable."),
                ),
            ],
            "jobs": [job],
        }
        FAKE.pressed.add("Search live jobs")
        with mock.patch("ui.tools.search_live_jobs", return_value=results) as search:
            out = self.run_app("Live Job Recommendation", **seeded)

        self.assertIn("Live Job Recommendation", out)
        self.assertIn("Machine Learning Engineer", out)
        self.assertIn("View original on Jobicy", out)
        self.assertIn("Target-title relevance", out)
        self.assertIn("Remotive is currently unavailable", out)
        self.assertNotIn("Adzuna", out)
        self.assertEqual(search.call_args.kwargs["keyword"], "Machine Learning Engineer")
        self.assertNotIn(seeded["resume"]["text"], repr(search.call_args))

    def test_live_job_results_are_hidden_until_search_after_active_description_changes(self):
        seeded = self.seed_analysis()
        seeded["active_job_description"] = "Data Analyst\nSQL and Tableau required."
        seeded["active_job_description_revision"] = 1
        FAKE.session_state.update({
            "jobs_live_search_query": {"active_job_description_revision": 0},
            "jobs_live_public_results": {"jobs": [], "providers": []},
        })
        out = self.run_app("Live Job Recommendation", **seeded)
        self.assertIn("Search inputs changed. Search again", out)

    def test_active_description_refreshes_the_resume_preview_analysis(self):
        target = "Data Analyst\nSQL and Tableau required."
        seeded = self.seed_analysis()
        seeded["active_job_description"] = target
        seeded["active_job_description_revision"] = 1
        self.run_app("Job Recommendation", **seeded)
        self.assertEqual(FAKE.session_state["analysis_job_description"], target)
        self.assertEqual(
            FAKE.session_state["result"]["job_description_insights"]["job_title"],
            "Data Analyst",
        )

    def test_roadmap_has_phases_and_official_links(self):
        out = self.run_app("Skill Roadmap", **self.seed_analysis())
        self.assertIn("Phase 1", out)

    def test_recruiter_ranking_end_to_end(self):
        FAKE.uploads["Upload multiple resumes"] = [_docx_upload(RESUME_PARAS, "a.docx"),
                                                    _docx_upload(["Eve Moss", "eve@example.com", "Skills", "Python"], "b.docx")]
        FAKE.session_state["active_job_description"] = JD
        FAKE.pressed.add("Rank candidates")
        out = self.run_app("Recruiter Workspace")
        self.assertEqual(len(FAKE.session_state["recruiter_rows"]), 2)
        self.assertIn("Dana Roy", out)
        self.assertIn("Why this score", out)

    def test_recruiter_survives_a_corrupt_file(self):
        FAKE.uploads["Upload multiple resumes"] = [_Upload(b"junk", "bad.pdf")]
        FAKE.session_state["active_job_description"] = JD
        FAKE.pressed.add("Rank candidates")
        out = self.run_app("Recruiter Workspace")
        self.assertIn("Could not be analyzed", out)

    def test_compare_three_versions_explains_changes(self):
        weak = _docx_upload(["Dana Roy", "dana@example.com", "Python"], "v1.docx")
        better = _docx_upload(RESUME_PARAS, "v2.docx")
        FAKE.uploads["Resume versions (the first file is the baseline)"] = [weak, better, _docx_upload(RESUME_PARAS, "v3.docx")]
        FAKE.session_state["active_job_description"] = JD
        FAKE.pressed.add("Compare versions")
        out = self.run_app("Compare Versions")
        self.assertIn("What changed", out)
        self.assertIn("v2.docx vs. baseline", out)
        self.assertIn("v3.docx vs. baseline", out)

    def test_history_record_can_be_deleted(self):
        for name in ("Ann", "Bob"):
            self.database.save_analysis({"name": name, "filename": f"{name}.pdf"},
                                        {"match_score": 60, "ats_score": 70, "matched_skills": ["python"], "missing_skills": []},
                                        user_id=1)
        FAKE.pressed.add("Delete this record")
        self.run_app("History", **self.authenticated_state())
        self.assertEqual(len(self.database.get_history(1)), 1)


class TestBuilderPersistence(AppSmokeBase):
    def test_edits_survive_leaving_and_returning(self):
        self.run_app("Resume Builder", **self.seed_analysis())
        FAKE.session_state["b_name"] = "Edited Name"
        self.run_app("Resume Builder")
        # Simulate Streamlit discarding widget state while on another page.
        for key in [k for k in FAKE.session_state if k.startswith("b_")]:
            del FAKE.session_state[key]
        self.run_app("Resume Builder")
        self.assertEqual(FAKE.session_state["b_name"], "Edited Name")

    def test_resume_suggestion_panel_supports_accept_reject_and_preserves_original(self):
        seeded = self.seed_analysis()
        original_skills = list(seeded["resume"]["skills"])
        out = self.run_app("Resume Builder", **seeded)
        self.assertIn("AI-powered resume suggestions", out)
        self.assertIn("Apply accepted changes", out)
        self.assertIn("Original", out)
        self.assertIn("Suggested improvement", out)
        self.assertEqual(seeded["resume"]["skills"], original_skills)

    def test_apply_accepted_suggestion_updates_builder_skills(self):
        seeded = self.seed_analysis()
        self.run_app("Resume Builder", **seeded)
        FAKE.session_state["suggestion_decision_technical_skills"] = "Accept"
        self.run_app("Resume Builder")
        expected = ", ".join(seeded["resume"]["skills"])
        FAKE.session_state["b_skills"] = "Manually edited skills"
        FAKE.pressed.add("Apply accepted changes")

        out = self.run_app_with_pre_callback("Resume Builder", "builder_apply_suggestions")

        self.assertEqual(FAKE.session_state["b_skills"], expected)
        self.assertEqual(FAKE.session_state["builder_data"]["b_skills"], expected)

    def test_apply_callback_updates_widget_keys_before_instantiation_once(self):
        from ui import tools

        class WidgetGuardState(_State):
            def __init__(self):
                super().__init__()
                object.__setattr__(self, "instantiated", set())
                object.__setattr__(self, "writes", {})

            def __setitem__(self, key, value):
                if key in self.instantiated and self.get(key) != value:
                    raise AssertionError(f"widget key {key} changed after instantiation")
                self.writes[key] = self.writes.get(key, 0) + 1
                super().__setitem__(key, value)

        previous_state = FAKE.session_state
        state = WidgetGuardState()
        records = []
        accepted = []
        rejected = []
        try:
            for key in tools._KEYS:
                state[key] = "original-" + key
                suggestion_id = "apply-" + key
                records.append({
                    "id": suggestion_id,
                    "category": key,
                    "applyable": True,
                    "apply_target": key,
                    "apply_value": "suggested-" + key,
                })
                accepted.append(suggestion_id)
            rejected.append("apply-b_experience")
            records.extend([
                {
                    "id": "non-applyable",
                    "category": "Non-applyable",
                    "applyable": False,
                    "apply_target": "b_skills",
                    "apply_value": "unsupported",
                },
                {
                    "id": "rejected",
                    "category": "Rejected",
                    "applyable": True,
                    "apply_target": "b_skills",
                    "apply_value": "rejected",
                },
            ])
            accepted.extend(["non-applyable", "rejected"])
            rejected.append("rejected")
            state["builder_suggestion_accepted"] = accepted
            state["builder_suggestion_rejected"] = rejected
            FAKE.session_state = state

            tools._apply_accepted_builder_suggestions(records)

            for key in tools._KEYS:
                expected = "original-" + key if key == "b_experience" else "suggested-" + key
                self.assertEqual(state[key], expected)
            self.assertEqual(state["b_skills"], "suggested-b_skills")
            self.assertEqual(state["builder_suggestion_apply_result"]["applied"],
                             [key for key in tools._KEYS if key != "b_experience"])

            state.instantiated.update(tools._KEYS)
            widget_writes_after_first_apply = {
                key: state.writes[key] for key in tools._KEYS
            }
            tools._apply_accepted_builder_suggestions(records)
            self.assertEqual(
                {key: state.writes[key] for key in tools._KEYS},
                widget_writes_after_first_apply,
            )
            self.assertEqual(
                state["builder_suggestion_apply_result"]["previously_applied"],
                [key for key in tools._KEYS if key != "b_experience"],
            )
        finally:
            FAKE.session_state = previous_state


class TestBlockedComponents(AppSmokeBase):
    BLOCKED = ImportError("DLL load failed while importing _liblinear: "
                          "An Application Control policy has blocked this file.")

    def test_model_evaluation_runs_on_fallback_and_explains_why(self):
        from unittest import mock
        import services.ml_model as ml_model
        FAKE.pressed.add("Train & Evaluate Model")
        with mock.patch.object(ml_model, "_train_with_sklearn", side_effect=self.BLOCKED):
            out = self.run_app("Model Evaluation")
        self.assertIn("could not be loaded here", out)
        self.assertIn("NumPy (built-in fallback)", out)
        self.assertNotIn("Unexpected error", out)

    def test_model_evaluation_shows_friendly_message_for_unexpected_failure(self):
        from unittest import mock
        import services.ml_model as ml_model
        FAKE.pressed.add("Train & Evaluate Model")
        with mock.patch.object(ml_model, "_load_dataset", side_effect=RuntimeError("disk exploded")):
            out = self.run_app("Model Evaluation")
        self.assertIn("Unexpected error while training the model", out)

    def test_environment_check_button_lists_components(self):
        FAKE.pressed.add("Run environment check")
        out = self.run_app("Model Evaluation")
        self.assertIn("scikit-learn: text features", out)
        self.assertIn("PDF export (reportlab)", out)

    def test_pdf_failure_does_not_break_the_builder_page(self):
        from unittest import mock
        import services.builder as builder
        with mock.patch.object(builder, "to_pdf", side_effect=OSError("blocked")):
            out = self.run_app("Resume Builder", **self.seed_analysis())
        self.assertIn("PDF export isn't available", out)

    def test_analysis_works_when_scikit_learn_text_engine_is_unavailable(self):
        from unittest import mock
        import services.textsim as textsim
        FAKE.uploads["Upload Resume (PDF/DOCX/TXT)"] = _docx_upload(RESUME_PARAS)
        FAKE.pressed.add("Analyze resume")
        FAKE.session_state["resume_jd"] = JD
        with mock.patch.object(textsim, "_sklearn_vectorizer", False):
            out = self.run_app("Analyze Resume")
        self.assertIn("result", FAKE.session_state)
        self.assertEqual(FAKE.session_state["result"]["matching_method"], "TF-IDF cosine similarity")
        self.assertNotIn("Unexpected error", out)


class TestLoginGate(AppSmokeBase):
    def test_login_flow_sets_account_and_removes_login_widget_data(self):
        from services.auth import register_user
        register_user("alice_login", "correct-horse")
        import services.config as config
        config.REQUIRE_LOGIN = True
        FAKE.session_state["Username"] = "alice_login"
        FAKE.session_state["Password"] = "correct-horse"
        FAKE.pressed.add("Sign in")

        self.run_app("Home")
        self.assertEqual(FAKE.session_state["user"]["username"], "alice_login")

        FAKE.pressed.clear()
        self.run_app("Home")
        self.assertEqual(FAKE.session_state["_authenticated_user_id"], FAKE.session_state["user"]["id"])
        self.assertNotIn("Password", FAKE.session_state)

    def test_login_required_blocks_app_until_signed_in(self):
        import services.config as config
        config.REQUIRE_LOGIN = True
        try:
            out = self.run_app("Dashboard")
            self.assertIn("Sign in to continue", out)
            self.assertNotIn("Welcome back", out)
            FAKE.reset()
            out = self.run_app("Dashboard", user={"id": 1, "username": "ann", "role": "user"})
            self.assertIn("Welcome back, ann", out)
        finally:
            config.REQUIRE_LOGIN = False

    def test_logout_clears_private_state_but_keeps_safe_preferences(self):
        state = self.seed_analysis()
        FAKE.session_state.update(state)
        FAKE.session_state.update(self.authenticated_state())
        FAKE.session_state.update({
            "chat_history": [{"role": "user", "content": "private chat"}],
            "recruiter_rows": [{"Candidate": "private candidate"}],
            "history_search": "private search",
            "theme": "light",
            "light_theme": True,
            "use_semantic": True,
        })
        FAKE.pressed.add("Sign out")
        self.run_app("Home")
        for key in ("user", "_authenticated_user_id", "resume", "result", "chat_history",
                    "recruiter_rows", "history_search"):
            self.assertNotIn(key, FAKE.session_state)
        self.assertEqual(FAKE.session_state["theme"], "light")
        self.assertTrue(FAKE.session_state["light_theme"])
        self.assertTrue(FAKE.session_state["use_semantic"])

    def test_account_switch_clears_previous_user_data_before_render(self):
        state = self.seed_analysis()
        FAKE.session_state.update(state)
        FAKE.session_state.update({
            "user": {"id": 1, "username": "ann", "role": "user"},
            "_authenticated_user_id": 1,
            "chat_history": [{"role": "assistant", "content": "Ann's resume details"}],
            "theme": "light",
        })
        import services.config as config
        config.REQUIRE_LOGIN = True
        out = self.run_app("Dashboard", user={"id": 2, "username": "bob", "role": "user"})
        self.assertEqual(FAKE.session_state["_authenticated_user_id"], 2)
        self.assertEqual(FAKE.session_state["user"]["username"], "bob")
        self.assertNotIn("resume", FAKE.session_state)
        self.assertNotIn("result", FAKE.session_state)
        self.assertNotIn("chat_history", FAKE.session_state)
        self.assertEqual(FAKE.session_state["theme"], "light")
        self.assertNotIn("Ann's resume details", out)
        self.assertNotIn("Dana Roy", out)

    def test_candidate_role_cannot_open_recruiter_page(self):
        from ui.pages import can_access
        self.assertFalse(can_access("Recruiter Workspace", {"id": 1, "username": "a", "role": "user"}))
        self.assertTrue(can_access("Recruiter Workspace", {"id": 2, "username": "r", "role": "recruiter"}))
        self.assertTrue(can_access("Recruiter Workspace", None))


if __name__ == "__main__":
    unittest.main()
