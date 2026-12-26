"""Tests for the resume builder: editing model and DOCX/PDF export."""
import io
import unittest

from docx import Document
from pypdf import PdfReader

from services import builder

DOC = {
    "name": "Dana Roy", "email": "dana@example.com", "phone": "9000000001",
    "linkedin": "", "github": "github.com/danaroy", "location": "Chennai",
    "summary": "Student interested in machine learning.",
    "education": [{"heading": "B.Tech in AI, 2029", "bullets": []}],
    "experience": [],
    "projects": [{"heading": "Resume Analyzer", "bullets": ["Built with Python & scikit-learn <v2>"]}],
    "skills": ["sql", "python", "docker"], "certifications": ["Cert A"], "achievements": [],
}


class TestEntries(unittest.TestCase):
    def test_round_trip(self):
        entries = [{"heading": "Project A", "bullets": ["did x", "did y"]}, {"heading": "Project B", "bullets": []}]
        self.assertEqual(builder.parse_entries(builder.entries_to_text(entries)), entries)

    def test_blank_input(self):
        self.assertEqual(builder.parse_entries("  \n\n "), [])

    def test_bullet_markers_stripped(self):
        self.assertEqual(builder.parse_entries("Head\n• one\n* two")[0]["bullets"], ["one", "two"])


class TestFromParsed(unittest.TestCase):
    def test_prefill_uses_only_parsed_data(self):
        resume = {"name": "A B", "email": "a@b.co", "skills": ["python"], "projects": ["Proj"],
                  "sections": {"summary": "Hello", "education": "BSc"}}
        doc = builder.from_parsed(resume)
        self.assertEqual(doc["summary"], "Hello")
        self.assertEqual(doc["skills"], ["python"])
        self.assertEqual(doc["experience"], [])
        self.assertEqual(doc["certifications"], [])

    def test_empty_resume_does_not_crash(self):
        self.assertEqual(builder.from_parsed({})["skills"], [])


class TestSkillReordering(unittest.TestCase):
    def test_only_reorders_never_adds(self):
        out = builder.reorder_skills_for_job(["sql", "python", "docker"], ["python", "pytorch"])
        self.assertEqual(out, ["python", "sql", "docker"])
        self.assertEqual(sorted(out), sorted(["sql", "python", "docker"]))


class TestHintsAndValidation(unittest.TestCase):
    def test_hints_warn_not_to_add_unowned_skills(self):
        hints = builder.optimization_hints(DOC, {"skill_gap_priority": [{"skill": "pytorch", "priority": "High"}],
                                                  "matched_skills": ["python"]})
        self.assertTrue(any("only if you genuinely" in h for h in hints))

    def test_hints_without_analysis(self):
        self.assertIn("Analyze", builder.optimization_hints(DOC, None)[0])

    def test_validation_flags_missing_fields(self):
        warnings = builder.validate(builder.empty_resume())
        self.assertTrue(any("name" in w for w in warnings))
        self.assertEqual(builder.validate(DOC), [])


class TestExport(unittest.TestCase):
    def test_docx_contains_content_for_each_template(self):
        for template in builder.TEMPLATES:
            text = "\n".join(p.text for p in Document(io.BytesIO(builder.to_docx(DOC, template))).paragraphs)
            self.assertIn("Dana Roy", text)
            self.assertIn("Resume Analyzer", text)
            self.assertIn("sql, python, docker", text)

    def test_pdf_is_valid_and_contains_content(self):
        for template in builder.TEMPLATES:
            data = builder.to_pdf(DOC, template)
            self.assertTrue(data.startswith(b"%PDF"))
            text = PdfReader(io.BytesIO(data)).pages[0].extract_text()
            self.assertIn("Dana Roy", text)
            self.assertIn("Built with Python & scikit-learn <v2>", text)

    def test_export_with_empty_document_does_not_crash(self):
        self.assertTrue(builder.to_pdf(builder.empty_resume()).startswith(b"%PDF"))
        self.assertTrue(len(builder.to_docx(builder.empty_resume())) > 0)

    def test_unknown_template_falls_back(self):
        self.assertTrue(builder.to_pdf(DOC, "Nope").startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
