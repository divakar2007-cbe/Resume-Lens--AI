"""Tests for the grounded resume Q&A assistant."""
import io
import unittest
import json
from unittest.mock import patch

from docx import Document

from services.analyzer import analyze_resume
from services.chat import ResumeChat, build_chunks, SUGGESTED_PROMPTS
from services.parser import parse_resume


class _Upload:
    def __init__(self, data, name):
        self._d, self.name = data, name

    def getvalue(self):
        return self._d


def _resume(paragraphs):
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return parse_resume(_Upload(buf.getvalue(), "r.docx"))


PARAS = [
    "Dana Roy", "dana@example.com | 9000000001", "github.com/danaroy",
    "Summary", "Student interested in machine learning.",
    "Education", "B.Tech in Artificial Intelligence, 2029",
    "Projects", "Built a resume analyzer using Python and scikit-learn.",
    "Skills", "Python, SQL, scikit-learn",
]
JD = "Machine Learning Engineer. Python, SQL, PyTorch and Docker required."


class TestResumeChat(unittest.TestCase):
    def setUp(self):
        self.resume = _resume(PARAS)
        self.analysis = analyze_resume(self.resume, JD)
        self.chat = ResumeChat(self.resume, self.analysis)

    def test_chunks_are_labelled_with_sections(self):
        sections = {c["section"] for c in build_chunks(self.resume)}
        self.assertIn("projects", sections)

    def test_projects_answer_quotes_resume(self):
        reply = self.chat.answer("Summarize my projects")
        self.assertIn("resume analyzer", reply["answer"])
        self.assertTrue(reply["grounded"])

    def test_skill_present_is_confirmed_with_evidence(self):
        reply = self.chat.answer("Did I mention Python?")
        self.assertTrue(reply["answer"].startswith("Yes"))

    def test_skill_absent_is_denied_not_invented(self):
        reply = self.chat.answer("Do I know Docker?")
        self.assertIn("not found in your resume", reply["answer"])

    def test_missing_requirements_come_from_analysis(self):
        reply = self.chat.answer("Which job requirements am I missing?")
        self.assertIn("docker", reply["answer"])
        self.assertIn("pytorch", reply["answer"])

    def test_missing_requirements_without_jd_asks_for_one(self):
        chat = ResumeChat(self.resume, analyze_resume(self.resume, ""))
        reply = chat.answer("What am I missing for the job?")
        self.assertIn("No job description", reply["answer"])
        self.assertFalse(reply["grounded"])

    def test_score_answer_labels_ats_as_heuristic(self):
        reply = self.chat.answer("What is my ATS score?")
        self.assertIn("not an official ATS score", reply["answer"])

    def test_unanswerable_question_says_so(self):
        reply = self.chat.answer("What is my favourite colour?")
        self.assertFalse(reply["grounded"])
        self.assertIn("couldn't find", reply["answer"])

    def test_missing_section_is_reported_not_invented(self):
        reply = self.chat.answer("List my certifications")
        self.assertIn("No certifications", reply["answer"])

    def test_no_analysis_does_not_invent_strengths(self):
        reply = ResumeChat(self.resume).answer("What are my strengths?")
        self.assertIn("Run an analysis first", reply["answer"])

    def test_empty_question(self):
        self.assertFalse(self.chat.answer("   ")["grounded"])

    def test_contact_marks_missing_fields(self):
        reply = self.chat.answer("What's my phone and linkedin?")
        self.assertIn("LinkedIn: not found in resume", reply["answer"])

    def test_retrieval_fallback_quotes_resume_line(self):
        reply = self.chat.answer("analyzer scikit-learn built")
        self.assertIn("resume analyzer", reply["answer"])

    def test_suggested_prompts_exist(self):
        self.assertGreaterEqual(len(SUGGESTED_PROMPTS), 5)


class TestSignatureQuestions(unittest.TestCase):
    """The six questions the assistant is advertised to answer."""

    def setUp(self):
        self.resume = _resume(PARAS)
        self.analysis = analyze_resume(self.resume, JD)
        self.chat = ResumeChat(self.resume, self.analysis)

    def test_strongest_skills_are_ranked_by_evidence_with_a_caveat(self):
        reply = self.chat.answer("What are my strongest skills?")
        self.assertIn("python", reply["answer"])
        self.assertIn("not by proficiency", reply["answer"])
        # the skill used in a project outranks skills only listed in the Skills section
        self.assertLess(reply["answer"].index("python"), reply["answer"].index("sql"))
        # the evidence is the lines the ranking rests on, including the project line
        self.assertTrue(any("resume analyzer" in ev["text"] for ev in reply["evidence"]))

    def test_job_suggestions_are_labelled_as_sample_profiles(self):
        reply = self.chat.answer("Which jobs suit my resume?")
        self.assertIn("not live job listings", reply["answer"])
        self.assertIn("missing", reply["answer"])

    def test_ats_improvement_lists_failing_checks_and_the_heuristic_caveat(self):
        reply = self.chat.answer("How can I improve my ATS compatibility?")
        self.assertIn("not an official ATS score", reply["answer"])
        self.assertIn("Checks to fix", reply["answer"])
        self.assertIn("Lowest-scoring factors", reply["answer"])

    def test_summary_advice_uses_only_resume_facts(self):
        reply = self.chat.answer("What should I add to my professional summary?")
        self.assertIn("Student interested in machine learning", reply["answer"])     # quotes the real summary
        self.assertIn("resume analyzer", reply["answer"])                           # real project
        self.assertIn("won't write achievements for you", reply["answer"])
        self.assertNotRegex(reply["answer"], r"\d+%")

    def test_summary_advice_when_there_is_no_summary(self):
        bare = _resume(["Eve Moss", "eve@example.com | 9000000002", "Skills", "Python"])
        reply = ResumeChat(bare, analyze_resume(bare, "")).answer("What should I add to my summary?")
        self.assertIn("No summary or objective section was detected", reply["answer"])

    def test_suitability_needs_a_job_description(self):
        chat = ResumeChat(self.resume, analyze_resume(self.resume, ""))
        reply = chat.answer("Am I suitable for a particular job description?")
        self.assertFalse(reply["grounded"])
        self.assertIn("job description", reply["answer"])

    def test_suitability_with_a_job_description_reports_real_numbers(self):
        reply = self.chat.answer("Am I suitable for this job?")
        self.assertIn(f"Job Match {self.analysis['match_score']}%", reply["answer"])
        self.assertIn("not a hiring prediction", reply["answer"])
        self.assertIn("pytorch", reply["answer"])

    def test_missing_requirements_question_is_not_hijacked_by_the_jobs_intent(self):
        reply = self.chat.answer("Which job requirements am I missing?")
        self.assertIn("Job requirements not demonstrated", reply["answer"])

    def test_weaknesses_question_is_not_hijacked_by_the_ats_intent(self):
        reply = self.chat.answer("What weaknesses should I improve?")
        self.assertIn("Areas to improve", reply["answer"])

    def test_grounded_answers_carry_evidence_and_ungrounded_ones_do_not(self):
        grounded = self.chat.answer("Summarize my projects")
        self.assertTrue(grounded["evidence"])
        self.assertTrue(all({"section", "text"} <= set(ev) for ev in grounded["evidence"]))
        self.assertEqual(self.chat.answer("What is my favourite colour?")["evidence"], [])

    def test_evidence_is_always_text_from_the_resume(self):
        resume_lines = {c["text"] for c in build_chunks(self.resume)}
        for prompt in SUGGESTED_PROMPTS:
            for ev in self.chat.answer(prompt)["evidence"]:
                self.assertIn(ev["text"], resume_lines)


class TestAssistantLLMProvider(unittest.TestCase):
    def setUp(self):
        self.resume = _resume(PARAS)
        self.analysis = analyze_resume(self.resume, JD)
        self.chat = ResumeChat(self.resume, self.analysis)

    @patch.dict("os.environ", {}, clear=True)
    def test_missing_credentials_use_grounded_retrieval(self):
        reply = self.chat.answer("Summarize my projects")
        self.assertEqual(reply.get("provider"), "retrieval")
        self.assertIn("resume analyzer", reply["answer"])
        self.assertTrue(reply["grounded"])

    @patch.dict("os.environ", {
        "RESUME_ANALYZER_LLM_PROVIDER": "openai-compatible",
        "RESUME_ANALYZER_LLM_API_KEY": "test-key",
        "RESUME_ANALYZER_LLM_MODEL": "test-model",
        "RESUME_ANALYZER_LLM_BASE_URL": "https://llm.example/v1",
    }, clear=True)
    @patch("urllib.request.urlopen")
    def test_provider_success_uses_evidence_and_history(self, urlopen):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({
                    "choices": [{"message": {"content": "Python and SQL are evidenced in your resume."}}]
                }).encode("utf-8")

        urlopen.return_value = Response()
        history = [{"role": "user", "content": "What skills do I have?"},
                   {"role": "assistant", "content": "Python and SQL are listed."}]
        reply = self.chat.answer("Explain why those matter", history)
        self.assertEqual(reply["provider"], "configured-llm")
        self.assertTrue(reply["grounded"])
        request = urlopen.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["model"], "test-model")
        self.assertEqual(body["messages"][1]["role"], "user")

    @patch.dict("os.environ", {
        "RESUME_ANALYZER_LLM_PROVIDER": "openai",
        "RESUME_ANALYZER_LLM_API_KEY": "test-key",
    }, clear=True)
    @patch("urllib.request.urlopen", side_effect=TimeoutError("timed out"))
    def test_provider_timeout_falls_back_to_retrieval(self, urlopen):
        reply = self.chat.answer("Summarize my projects")
        self.assertEqual(reply["provider"], "retrieval")
        self.assertIn("resume analyzer", reply["answer"])
        self.assertIn("fallback", reply["llm_error"].lower())

    @patch.dict("os.environ", {}, clear=True)
    def test_follow_up_question_keeps_recent_context(self):
        history = [{"role": "user", "content": "What projects did I build?"},
                   {"role": "assistant", "content": "You built a resume analyzer using Python."}]
        resolved = self.chat._resolve_question("Which skills did that use?", history)
        self.assertIn("Previous question:", resolved)
        self.assertIn("What projects did I build?", resolved)

    @patch.dict("os.environ", {
        "RESUME_ANALYZER_LLM_PROVIDER": "openai",
        "RESUME_ANALYZER_LLM_API_KEY": "test-key",
    }, clear=True)
    @patch("urllib.request.urlopen")
    def test_invalid_provider_response_falls_back(self, urlopen):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"unexpected": "response"}'

        urlopen.return_value = Response()
        reply = self.chat.answer("Which job requirements am I missing?")
        self.assertEqual(reply["provider"], "retrieval")
        self.assertIn("pytorch", reply["answer"].lower())


if __name__ == "__main__":
    unittest.main()
