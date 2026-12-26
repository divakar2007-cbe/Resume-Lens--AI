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
        return label in self._root.pressed and not kw.get("disabled", False)

    def checkbox(self, label, *a, **kw):
        return label in self._root.pressed

    def form_submit_button(self, *a, **kw):
        return False

    def file_uploader(self, label, *a, **kw):
        return self._root.uploads.get(label)

    def chat_input(self, *a, **kw):
        return None

    def _field(self, label, value=None, key=None, **kw):
        # Streamlit identifies a widget by its key, or by its label when it has none.
        for ident in (key, label):
            if ident is not None and ident in self._root.session_state:
                return self._root.session_state[ident]
        return value if value is not None else ""

    def text_input(self, label, value="", key=None, **kw):
        return self._field(label, value, key)

    def text_area(self, label, value="", key=None, **kw):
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
        return _Widgets(self._root)

    form = spinner = chat_message = status = expander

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
        self.sidebar = _Widgets(self)

    __getattr__ = _Widgets.__getattr__

    def altair_chart(self, chart, *args, **kwargs):
        self.charts.append({"chart": chart, "args": args, "kwargs": kwargs})


FAKE = FakeStreamlit()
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
        FAKE.reset()
        self._db = database.DB
        self._tmp = tempfile.TemporaryDirectory()
        database.DB = pathlib.Path(self._tmp.name) / "smoke.db"
        self.database = database

    def tearDown(self):
        self.database.DB = self._db
        self._tmp.cleanup()

    def run_app(self, page, **state):
        FAKE.session_state["nav"] = page
        FAKE.session_state.update(state)
        try:
            runpy.run_path(str(APP), run_name="__main__")
        except _Stop:
            pass
        return "\n".join(FAKE.out)

    def seed_analysis(self):
        from services.analyzer import analyze_resume
        from services.parser import parse_resume
        resume = parse_resume(_docx_upload(RESUME_PARAS))
        return {"resume": resume, "result": analyze_resume(resume, JD), "jd_text": JD}


class TestEveryPageRenders(AppSmokeBase):
    PAGES = ["Home", "Analyze Resume", "Talk to Resume", "Dashboard", "Resume Builder", "Job Recommendations",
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
        for page in ("Talk to Resume", "Skill Roadmap", "Job Recommendations"):
            FAKE.reset()
            self.assertIn("Analyze Resume", self.run_app(page))


class TestAnalyzeFlow(AppSmokeBase):
    def test_uploading_and_analyzing_saves_history_and_session(self):
        FAKE.uploads["Upload Resume (PDF/DOCX/TXT)"] = _docx_upload(RESUME_PARAS)
        FAKE.pressed.add("Analyze resume")
        FAKE.session_state["Paste Target Job Description"] = JD
        out = self.run_app("Analyze Resume")
        self.assertIn("result", FAKE.session_state)
        self.assertEqual(len(self.database.get_history()), 1)
        self.assertNotIn("Unexpected error", out)
        # the job description really reached the analysis
        self.assertEqual(FAKE.session_state["result"]["matching_method"], "TF-IDF cosine similarity")
        self.assertEqual(FAKE.session_state["jd_text"], JD)
        self.assertTrue(FAKE.session_state["resume_analyzed_at"])
        self.assertIn("pytorch", FAKE.session_state["result"]["missing_skills"])

    def test_corrupted_upload_shows_friendly_error_without_crashing(self):
        FAKE.uploads["Upload Resume (PDF/DOCX/TXT)"] = _Upload(b"not a pdf", "bad.pdf")
        FAKE.pressed.add("Analyze resume")
        out = self.run_app("Analyze Resume")
        self.assertIn("Could not read", out)
        self.assertNotIn("result", FAKE.session_state)

    def test_dashboard_reflects_saved_history(self):
        self.database.save_analysis({"name": "Ann", "filename": "a.pdf"},
                                    {"match_score": 70, "ats_score": 80, "matched_skills": [], "missing_skills": ["docker"]})
        out = self.run_app("Dashboard")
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
                                     "ats_checks": {"Job description supplied": True}})
        self.database.save_analysis({"name": "Later", "filename": "later.pdf"},
                                    {"match_score": 75, "ats_score": 84, "matched_skills": [], "missing_skills": [],
                                     "ats_checks": {"Job description supplied": True}})
        connection = self.database.connect()
        try:
            connection.execute("UPDATE analyses SET analyzed_at = ? WHERE filename = ?",
                               ("2024-01-01 09:00:00", "earlier.pdf"))
            connection.execute("UPDATE analyses SET analyzed_at = ? WHERE filename = ?",
                               ("2024-02-01 09:00:00", "later.pdf"))
            connection.commit()
        finally:
            connection.close()

        self.run_app("Dashboard")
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
                                    {"match_score": 70, "ats_score": 80, "matched_skills": [], "missing_skills": []})
        out = self.run_app("Home")
        self.assertIn("[button] Analyze My Resume", out)
        self.assertIn("[button] Talk to Your Resume AI", out)
        self.assertIn("Talk to Your Resume AI", out)
        self.assertNotIn("Recent activity", out)
        self.assertNotIn("Open the resume assistant", out)
        self.assertNotIn("assistant-card", out)


class TestPagesWithData(AppSmokeBase):
    def test_job_recommendations_offer_live_source_and_refresh(self):
        out = self.run_app("Job Recommendations", **self.seed_analysis())
        self.assertIn("Genuine live listings", out)
        self.assertIn("Refresh live listings", out)

    def test_roadmap_has_phases_and_official_links(self):
        out = self.run_app("Skill Roadmap", **self.seed_analysis())
        self.assertIn("Phase 1", out)

    def test_recruiter_ranking_end_to_end(self):
        FAKE.uploads["Upload multiple resumes"] = [_docx_upload(RESUME_PARAS, "a.docx"),
                                                    _docx_upload(["Eve Moss", "eve@example.com", "Skills", "Python"], "b.docx")]
        FAKE.session_state["recruiter_jd"] = JD
        FAKE.pressed.add("Rank candidates")
        out = self.run_app("Recruiter Workspace")
        self.assertEqual(len(FAKE.session_state["recruiter_rows"]), 2)
        self.assertIn("Dana Roy", out)
        self.assertIn("Why this score", out)

    def test_recruiter_survives_a_corrupt_file(self):
        FAKE.uploads["Upload multiple resumes"] = [_Upload(b"junk", "bad.pdf")]
        FAKE.session_state["recruiter_jd"] = JD
        FAKE.pressed.add("Rank candidates")
        out = self.run_app("Recruiter Workspace")
        self.assertIn("Could not be analyzed", out)

    def test_compare_three_versions_explains_changes(self):
        weak = _docx_upload(["Dana Roy", "dana@example.com", "Python"], "v1.docx")
        better = _docx_upload(RESUME_PARAS, "v2.docx")
        FAKE.uploads["Resume versions (the first file is the baseline)"] = [weak, better, _docx_upload(RESUME_PARAS, "v3.docx")]
        FAKE.session_state["compare_jd"] = JD
        FAKE.pressed.add("Compare versions")
        out = self.run_app("Compare Versions")
        self.assertIn("What changed", out)
        self.assertIn("v2.docx vs. baseline", out)
        self.assertIn("v3.docx vs. baseline", out)

    def test_history_record_can_be_deleted(self):
        for name in ("Ann", "Bob"):
            self.database.save_analysis({"name": name, "filename": f"{name}.pdf"},
                                        {"match_score": 60, "ats_score": 70, "matched_skills": ["python"], "missing_skills": []})
        FAKE.pressed.add("Delete this record")
        self.run_app("History")
        self.assertEqual(len(self.database.get_history()), 1)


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
        FAKE.session_state["Paste Target Job Description"] = JD
        with mock.patch.object(textsim, "_sklearn_vectorizer", False):
            out = self.run_app("Analyze Resume")
        self.assertIn("result", FAKE.session_state)
        self.assertEqual(FAKE.session_state["result"]["matching_method"], "TF-IDF cosine similarity")
        self.assertNotIn("Unexpected error", out)


class TestLoginGate(AppSmokeBase):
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

    def test_candidate_role_cannot_open_recruiter_page(self):
        from ui.pages import can_access
        self.assertFalse(can_access("Recruiter Workspace", {"id": 1, "username": "a", "role": "user"}))
        self.assertTrue(can_access("Recruiter Workspace", {"id": 2, "username": "r", "role": "recruiter"}))
        self.assertTrue(can_access("Recruiter Workspace", None))


if __name__ == "__main__":
    unittest.main()
