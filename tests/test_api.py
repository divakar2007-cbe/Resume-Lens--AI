import io
import pathlib
import tempfile
import unittest

from fastapi.testclient import TestClient

from backend.main import app
from services import database


class TestFastAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._original_db = database.DB
        cls._tmpdir = tempfile.TemporaryDirectory()
        database.DB = pathlib.Path(cls._tmpdir.name) / "api.db"
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        database.DB = cls._original_db
        cls._tmpdir.cleanup()

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_analyze_txt_resume(self):
        content = (
            b"Dana Roy\nDana@example.com\nPython, SQL, Pandas\n"
            b"Summary\nMachine learning student.\n"
            b"Projects\nBuilt a Python data analysis project."
        )
        response = self.client.post(
            "/api/analyze",
            files={"file": ("resume.txt", io.BytesIO(content), "text/plain")},
            data={"job_description": "Python and SQL data analyst"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("resume_id", body)
        self.assertIn("ats_score", body)
        self.assertIn("match_score", body)


if __name__ == "__main__":
    unittest.main()
