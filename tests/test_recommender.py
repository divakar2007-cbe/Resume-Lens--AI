"""Tests for services.recommender — job matching against candidate skills."""
import unittest
import json
from unittest.mock import patch

from services.recommender import recommend_jobs, fetch_live_jobs, match_live_job


class TestRecommendJobs(unittest.TestCase):
    def test_returns_all_jobs_sorted_by_match_descending(self):
        rows = recommend_jobs(["python", "sql", "pandas", "excel", "data analysis"])
        scores = [r["Match"] for r in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_perfect_match_scores_100(self):
        rows = recommend_jobs(["python", "sql", "excel", "data analysis", "pandas"])
        data_analyst = next(r for r in rows if r["Job Role"] == "Data Analyst")
        self.assertEqual(data_analyst["Match"], 100)

    def test_no_matching_skills_scores_zero_everywhere(self):
        rows = recommend_jobs(["photoshop", "illustrator"])
        self.assertTrue(all(r["Match"] == 0 for r in rows))

    def test_empty_skills_list_does_not_crash(self):
        rows = recommend_jobs([])
        self.assertTrue(all(r["Match"] == 0 for r in rows))

    def test_aiml_role_is_distinct_and_correctly_named(self):
        rows = recommend_jobs(["python", "machine learning", "deep learning", "pytorch", "numpy"])
        aiml = next(r for r in rows if r["Job Role"].startswith("AIML Engineer"))
        self.assertIn("Artificial Intelligence and Machine Learning", aiml["Job Role"])
        self.assertFalse(any(r["Job Role"] == "AI/NLP Engineer" for r in rows))


class TestLiveJobs(unittest.TestCase):
    def _response(self, payload):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps(payload).encode("utf-8")
        return Response()

    @patch("urllib.request.urlopen")
    def test_public_live_source_normalizes_real_fields(self, urlopen):
        urlopen.return_value = self._response({"jobs": [{
            "title": "Python Developer",
            "company_name": "Example Co",
            "candidate_required_location": "Europe",
            "job_type": "full_time",
            "tags": ["Python", "SQL"],
            "description": "<p>Build APIs with Python and SQL.</p>",
            "publication_date": "2026-12-20",
            "url": "https://remotive.com/remote-jobs/example-python",
        }]})
        fetched = fetch_live_jobs(role="Python")
        self.assertTrue(fetched["ok"])
        self.assertEqual(fetched["source"], "Remotive")
        self.assertEqual(fetched["jobs"][0]["application_url"], "https://remotive.com/remote-jobs/example-python")
        self.assertEqual(fetched["jobs"][0]["company"], "Example Co")

    @patch("urllib.request.urlopen")
    def test_remotive_can_request_the_complete_public_feed_without_a_top_limit(self, urlopen):
        urlopen.return_value = self._response({"jobs": []})
        fetched = fetch_live_jobs(limit=None)
        self.assertTrue(fetched["ok"])
        request_url = urlopen.call_args.args[0].full_url
        self.assertNotIn("limit=", request_url)

    @patch("urllib.request.urlopen", side_effect=TimeoutError("timed out"))
    def test_unavailable_source_returns_error_without_fake_jobs(self, urlopen):
        fetched = fetch_live_jobs()
        self.assertFalse(fetched["ok"])
        self.assertEqual(fetched["jobs"], [])
        self.assertIn("unavailable", fetched["error"])

    @patch("urllib.request.urlopen")
    def test_invalid_api_payload_returns_error_without_fake_jobs(self, urlopen):
        urlopen.return_value = self._response({"unexpected": "response"})
        fetched = fetch_live_jobs()
        self.assertFalse(fetched["ok"])
        self.assertEqual(fetched["jobs"], [])

    def test_matching_is_resume_specific_and_never_adds_missing_skills(self):
        resume = {"skills": ["python", "sql"], "text": "Python developer; built APIs with SQL.", "experience_years": 2}
        job = {
            "title": "Python Developer",
            "description": "Requirements: 3+ years of Python and SQL experience. Docker is required.",
            "required_skills": ["Python", "SQL", "Docker"],
        }
        matched = match_live_job(resume, job)
        self.assertIn("python", matched["matched_skills"])
        self.assertIn("docker", matched["missing_skills"])
        self.assertEqual(matched["experience_requirement"], 3)
        self.assertIn("Needs", matched["experience_status"])


if __name__ == "__main__":
    unittest.main()
