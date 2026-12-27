"""Offline tests for provider integrations, public caching, filters, and matching."""
import json
import unittest
import urllib.error
from io import BytesIO
from unittest.mock import patch

from services.live_jobs.adzuna import ENDPOINT as ADZUNA_ENDPOINT, fetch_adzuna_jobs
from services.live_jobs.base import ProviderError, fetch_json, provider_result
from services.live_jobs.cache import (
    PublicJobCache,
    PUBLIC_JOB_CACHE,
    REMOTIVE_PUBLIC_CACHE,
)
from services.live_jobs.config import adzuna_credentials
from services.live_jobs.eligibility import (
    ELIGIBILITY_UNCLEAR,
    INDIA_ELIGIBLE,
    REGION_RESTRICTED,
    WORLDWIDE_REMOTE,
    classify_eligibility,
)
from services.live_jobs.jobicy import ENDPOINT as JOBICY_ENDPOINT, fetch_jobicy_jobs
from services.live_jobs.location import (
    adzuna_country_code,
    jobicy_geo_slug,
    location_match_type,
    provider_location_query,
)
from services.live_jobs.matcher import match_job
from services.live_jobs.normalizer import (
    normalize_adzuna,
    normalize_jobicy,
    safe_https_url,
)
from services.live_jobs.service import deduplicate_jobs, filter_jobs, search_live_jobs


class _Response:
    def __init__(self, value):
        self.body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


class TestHTTPProviderBoundary(unittest.TestCase):
    @patch("services.live_jobs.base.urllib.request.urlopen")
    def test_decodes_json_and_uses_bounded_timeout(self, urlopen):
        urlopen.return_value = _Response({"results": []})
        payload = fetch_json("Adzuna", ADZUNA_ENDPOINT, {"what": "Python"}, timeout=3)
        self.assertEqual(payload, {"results": []})
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 3)
        self.assertIn("what=Python", urlopen.call_args.args[0].full_url)

    @patch(
        "services.live_jobs.base.urllib.request.urlopen",
        side_effect=urllib.error.HTTPError("https://example.test", 429, "limited", {}, BytesIO()),
    )
    def test_rate_limit_has_a_safe_provider_error(self, _urlopen):
        with self.assertRaises(ProviderError) as caught:
            fetch_json("Jobicy", JOBICY_ENDPOINT, {})
        self.assertEqual(caught.exception.code, "rate_limit")
        self.assertIn("rate-limited", caught.exception.message)

    @patch(
        "services.live_jobs.base.urllib.request.urlopen",
        side_effect=urllib.error.HTTPError("https://example.test", 401, "unauthorized", {}, BytesIO()),
    )
    def test_auth_failure_does_not_expose_request_url_or_credentials(self, _urlopen):
        with self.assertRaises(ProviderError) as caught:
            fetch_json("Adzuna", ADZUNA_ENDPOINT, {"app_key": "do-not-show"})
        self.assertEqual(caught.exception.code, "authentication")
        self.assertNotIn("do-not-show", caught.exception.message)

    @patch("services.live_jobs.base.urllib.request.urlopen", side_effect=TimeoutError())
    def test_timeout_is_reported_without_raw_exception_details(self, _urlopen):
        with self.assertRaises(ProviderError) as caught:
            fetch_json("Jobicy", JOBICY_ENDPOINT, {})
        self.assertEqual(caught.exception.code, "timeout")

    @patch("services.live_jobs.base.urllib.request.urlopen", return_value=_Response(b"not-json"))
    def test_invalid_json_is_reported(self, _urlopen):
        with self.assertRaises(ProviderError) as caught:
            fetch_json("Jobicy", JOBICY_ENDPOINT, {})
        self.assertEqual(caught.exception.code, "invalid_response")


class TestAdzunaProvider(unittest.TestCase):
    def test_missing_credentials_is_reported_without_network_access(self):
        with patch("services.live_jobs.adzuna.fetch_json") as fetch:
            result = fetch_adzuna_jobs(keyword="Python")
        self.assertFalse(result["ok"])
        self.assertFalse(result["configured"])
        self.assertEqual(result["error_code"], "not_configured")
        fetch.assert_not_called()

    @patch("services.live_jobs.adzuna.fetch_json")
    def test_india_endpoint_and_fields_are_normalized(self, fetch):
        fetch.return_value = {"results": [{
            "id": "adzuna-1",
            "title": "Python Developer Intern",
            "company": {"display_name": "Example Labs"},
            "location": {"display_name": "Bengaluru, India"},
            "description": "<p>Python and SQL role.</p>",
            "created": "2026-12-20T10:00:00Z",
            "salary_min": 300000,
            "salary_max": 500000,
            "contract_time": "full_time",
            "contract_type": "permanent",
            "redirect_url": "http://www.adzuna.co.in/jobs/land/ad/123",
        }]}
        result = fetch_adzuna_jobs(
            keyword="Python",
            location="Bengaluru",
            employment_type="Full-time",
            app_id="test-app",
            app_key="test-key",
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["jobs"][0]["provider"], "Adzuna")
        self.assertEqual(result["jobs"][0]["country"], "India")
        self.assertEqual(result["jobs"][0]["employment_type"], "Full-time")
        self.assertEqual(result["jobs"][0]["application_url"], "https://www.adzuna.co.in/jobs/land/ad/123")
        self.assertEqual(result["jobs"][0]["currency"], "INR")
        self.assertEqual(fetch.call_args.args[1], ADZUNA_ENDPOINT.format(country="in", page=1))
        self.assertEqual(fetch.call_args.args[2]["what"], "Python")
        self.assertEqual(fetch.call_args.args[2]["where"], "Bengaluru")
        self.assertEqual(fetch.call_args.args[2]["app_key"], "test-key")
        self.assertNotIn("test-key", repr(result))

    @patch("services.live_jobs.adzuna.fetch_json")
    def test_adzuna_follows_all_reported_pages_for_selected_country(self, fetch):
        def raw_job(index):
            return {
                "id": index,
                "title": f"Analyst {index}",
                "company": {"display_name": "Example"},
                "location": {"display_name": "London"},
                "description": "Python and SQL role.",
                "redirect_url": f"https://example.com/jobs/{index}",
            }

        fetch.side_effect = [
            {"count": 51, "results": [raw_job(index) for index in range(50)]},
            {"count": 51, "results": [raw_job(50)]},
        ]
        result = fetch_adzuna_jobs(app_id="id", app_key="key", country="gb")
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["jobs"]), 51)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(
            fetch.call_args_list[1].args[1],
            ADZUNA_ENDPOINT.format(country="gb", page=2),
        )
        self.assertEqual(result["jobs"][0]["country"], "United Kingdom")

    @patch("services.live_jobs.adzuna.fetch_json", return_value={"unexpected": []})
    def test_invalid_api_shape_is_not_treated_as_an_empty_success(self, _fetch):
        result = fetch_adzuna_jobs(app_id="a", app_key="b")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "invalid_response")

    @patch(
        "services.live_jobs.adzuna.fetch_json",
        side_effect=ProviderError("authentication", "Adzuna rejected the request."),
    )
    def test_authentication_failure_is_explicit(self, _fetch):
        result = fetch_adzuna_jobs(app_id="a", app_key="b")
        self.assertEqual(result["error_code"], "authentication")
        self.assertFalse(result["jobs"])


class TestAdzunaCredentials(unittest.TestCase):
    def test_empty_credentials_are_returned_as_empty_strings(self):
        credentials = adzuna_credentials(
            environ={"ADZUNA_APP_ID": "  ", "ADZUNA_APP_KEY": ""},
            secrets={"ADZUNA_APP_ID": "", "ADZUNA_APP_KEY": "   "},
        )
        self.assertEqual(credentials, ("", ""))

    def test_environment_credentials_are_supported(self):
        credentials = adzuna_credentials(
            environ={"ADZUNA_APP_ID": " env-id ", "ADZUNA_APP_KEY": " env-key "},
            secrets={},
        )
        self.assertEqual(credentials, ("env-id", "env-key"))

    def test_valid_streamlit_secret_credentials_are_supported(self):
        credentials = adzuna_credentials(
            environ={},
            secrets={"ADZUNA_APP_ID": "secret-id", "ADZUNA_APP_KEY": "secret-key"},
        )
        self.assertEqual(credentials, ("secret-id", "secret-key"))

    def test_lazy_missing_secrets_proxy_is_not_truthiness_checked(self):
        class StreamlitSecretNotFoundError(FileNotFoundError):
            pass

        class MissingSecretsProxy:
            def __bool__(self):
                raise StreamlitSecretNotFoundError("No secrets found")

            def get(self, _key):
                return None

        credentials = adzuna_credentials(environ={}, secrets=MissingSecretsProxy())
        self.assertEqual(credentials, ("", ""))


class TestJobicyProvider(unittest.TestCase):
    @patch("services.live_jobs.jobicy.fetch_json")
    def test_public_india_search_uses_documented_filters_and_keeps_source_url(self, fetch):
        fetch.return_value = {
            "success": True,
            "jobs": [{
                "id": 91,
                "jobTitle": "Junior Python Engineer",
                "companyName": "Remote Example",
                "jobGeo": "India",
                "jobLevel": "Junior",
                "jobLevelSlugs": ["junior"],
                "jobType": ["Full-Time"],
                "jobTypeSlugs": ["full-time"],
                "jobIndustry": ["Engineering"],
                "jobDescription": "<p>Build Python APIs.</p>",
                "pubDate": "2026-12-20T10:00:00+00:00",
                "salaryMin": 800000,
                "salaryMax": 1200000,
                "salaryCurrency": "INR",
                "salaryPeriod": "yearly",
                "url": "https://jobicy.com/jobs/91-junior-python-engineer",
            }],
        }
        result = fetch_jobicy_jobs(
            keyword="Python",
            geo="india",
            employment_type="Full-time",
            experience_level="Junior",
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["jobs"][0]["provider"], "Jobicy")
        self.assertEqual(result["jobs"][0]["application_url"], "https://jobicy.com/jobs/91-junior-python-engineer")
        self.assertEqual(result["jobs"][0]["salary_period"], "yearly")
        self.assertEqual(fetch.call_args.args[1], JOBICY_ENDPOINT)
        self.assertEqual(fetch.call_args.args[2]["geo"], "india")
        self.assertEqual(fetch.call_args.args[2]["tag"], "Python")
        self.assertEqual(fetch.call_args.args[2]["level"], "junior")
        self.assertEqual(fetch.call_args.args[2]["type"], "full-time")

    @patch("services.live_jobs.jobicy.fetch_json")
    def test_jobicy_follows_cursor_pages_and_preserves_every_job(self, fetch):
        def job(job_id):
            return {
                "id": job_id,
                "jobTitle": f"Engineer {job_id}",
                "companyName": "Example",
                "jobGeo": "Canada",
                "jobDescription": "Python engineering work.",
                "url": f"https://jobicy.com/jobs/{job_id}",
            }

        fetch.side_effect = [
            {"jobs": [job(1)], "hasMore": True, "nextCursor": "cursor-next"},
            {"jobs": [job(2)], "hasMore": False, "nextCursor": None},
        ]
        result = fetch_jobicy_jobs(geo="canada")
        self.assertTrue(result["ok"])
        self.assertEqual([job["id"] for job in result["jobs"]], ["1", "2"])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(fetch.call_args_list[1].args[2]["cursor"], "cursor-next")

    @patch("services.live_jobs.jobicy.fetch_json", return_value={"success": True, "jobs": []})
    def test_empty_jobs_is_a_valid_empty_result(self, _fetch):
        result = fetch_jobicy_jobs()
        self.assertTrue(result["ok"])
        self.assertEqual(result["jobs"], [])

    @patch("services.live_jobs.jobicy.fetch_json", return_value={"success": False, "error": "details"})
    def test_provider_error_payload_is_not_displayed(self, _fetch):
        result = fetch_jobicy_jobs()
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "invalid_response")
        self.assertNotIn("details", result["error"])


class TestNormalization(unittest.TestCase):
    def test_missing_adzuna_optional_fields_remain_unavailable(self):
        job = normalize_adzuna({
            "id": 1,
            "title": "Analyst",
            "location": {},
            "redirect_url": "https://www.adzuna.in/jobs/1",
        })
        self.assertEqual(job["country"], "India")
        self.assertEqual(job["salary_min"], None)
        self.assertEqual(job["salary_max"], None)
        self.assertEqual(job["currency"], None)
        self.assertIsNone(job["posted_date"])
        self.assertEqual(job["location"], "Location not provided")

    def test_jobicy_html_is_plain_text_and_missing_salary_stays_empty(self):
        job = normalize_jobicy({
            "id": 2,
            "jobTitle": "AI Engineer",
            "companyName": "Example",
            "jobGeo": "Anywhere",
            "jobDescription": "<p>Use Python &amp; SQL.</p><script>do not render</script>",
            "url": "https://jobicy.com/jobs/2",
        })
        self.assertEqual(job["description"], "Use Python & SQL.")
        self.assertNotIn("do not render", job["description"])
        self.assertIsNone(job["salary_min"])
        self.assertIsNone(job["posted_date"])
        self.assertEqual(job["work_mode"], "Remote")
        self.assertEqual(job["eligibility"], "Anywhere")

    def test_invalid_dates_and_non_https_application_urls_are_rejected(self):
        self.assertIsNone(safe_https_url("javascript:alert(1)"))
        self.assertIsNone(safe_https_url("http://example.com/job"))
        self.assertIsNone(safe_https_url("https://127.0.0.1/job"))
        self.assertIsNone(safe_https_url("https://example.com:444/job"))
        self.assertIsNone(normalize_adzuna({
            "title": "Unsafe link",
            "redirect_url": "javascript:alert(1)",
        }))


class TestPublicCacheAndPrivacy(unittest.TestCase):
    def test_public_cache_expires_and_returns_independent_copies(self):
        current_time = [0]
        cache = PublicJobCache(ttl_seconds=10, clock=lambda: current_time[0])
        calls = []

        def fetch():
            calls.append(1)
            return {"ok": True, "jobs": [{"title": "Public listing"}]}

        first = cache.get_or_fetch(("Jobicy", "python"), fetch)
        first["jobs"][0]["title"] = "changed by caller"
        second = cache.get_or_fetch(("Jobicy", "python"), fetch)
        self.assertEqual(second["jobs"][0]["title"], "Public listing")
        self.assertEqual(len(calls), 1)
        current_time[0] = 10
        cache.get_or_fetch(("Jobicy", "python"), fetch)
        self.assertEqual(len(calls), 2)

    def test_match_results_are_computed_from_the_active_resume_not_cached(self):
        public_job = {
            "provider": "Jobicy",
            "id": "private-check",
            "title": "Python Engineer",
            "description": "Python and SQL are required. " * 8,
            "required_skills": [],
            "tags": [],
        }
        result_a = match_job({"skills": ["python"], "text": "Python Engineer"}, public_job)
        result_b = match_job({"skills": ["SQL"], "text": "Data Analyst"}, public_job)
        self.assertNotEqual(result_a["matched_skills"], result_b["matched_skills"])
        self.assertNotIn("match_score", public_job)
        self.assertNotIn("skills", public_job)

    def test_worldwide_provider_routing_passes_selected_location_to_supported_apis(self):
        PUBLIC_JOB_CACHE.clear()
        REMOTIVE_PUBLIC_CACHE.clear()
        with patch("services.live_jobs.service.fetch_jobicy_jobs", return_value=provider_result("Jobicy")) as jobicy, \
             patch("services.live_jobs.service.fetch_remotive_jobs", return_value=provider_result("Remotive")) as remotive:
            search_live_jobs(
                keyword="Data Analyst",
                country="United Kingdom",
                region="Greater London",
                city="London",
            )
            search_live_jobs(
                keyword="Data Analyst",
                country="Canada",
                region="Ontario",
                city="Toronto",
            )
        self.assertEqual(
            [call.kwargs["geo"] for call in jobicy.call_args_list],
            ["uk", "canada"],
        )
        self.assertEqual(remotive.call_args.args[1], "")
        PUBLIC_JOB_CACHE.clear()
        REMOTIVE_PUBLIC_CACHE.clear()

    def test_uae_search_uses_jobicy_geo_and_reports_adzuna_coverage_limit(self):
        PUBLIC_JOB_CACHE.clear()
        REMOTIVE_PUBLIC_CACHE.clear()
        with patch("services.live_jobs.service.fetch_jobicy_jobs", return_value=provider_result("Jobicy")) as jobicy, \
             patch("services.live_jobs.service.fetch_remotive_jobs", return_value=provider_result("Remotive")):
            result = search_live_jobs(country="United Arab Emirates", city="Dubai")
        self.assertEqual(jobicy.call_args.kwargs["geo"], "united-arab-emirates")
        self.assertEqual(
            [status["provider"] for status in result["providers"]],
            ["Jobicy", "Remotive"],
        )
        PUBLIC_JOB_CACHE.clear()
        REMOTIVE_PUBLIC_CACHE.clear()

    def test_country_and_city_matching_distinguishes_physical_and_remote_eligibility(self):
        for country, code in (
            ("India", "in"),
            ("United Kingdom", "gb"),
            ("USA", "us"),
            ("Canada", "ca"),
            ("Singapore", "sg"),
            ("Germany", "de"),
            ("Australia", "au"),
        ):
            with self.subTest(country=country):
                self.assertEqual(adzuna_country_code(country), code)
        self.assertEqual(jobicy_geo_slug("United Arab Emirates"), "united-arab-emirates")
        self.assertEqual(
            provider_location_query("Chennai", "Tamil Nadu", "India"),
            "Chennai, Tamil Nadu",
        )
        self.assertEqual(
            provider_location_query("Toronto", "Ontario", "Canada"),
            "Toronto, Ontario",
        )
        self.assertEqual(
            provider_location_query("Chennai, Tamil Nadu, India", "", "India"),
            "Chennai, Tamil Nadu",
        )
        self.assertEqual(
            location_match_type(
                {"provider": "Adzuna", "location": "London, Greater London",
                 "country": "United Kingdom", "work_mode": "On-site"},
                "United Kingdom", "Greater London", "London",
            ),
            "City / area",
        )
        restricted = {
            "provider": "Remotive",
            "location": "USA, Canada",
            "eligibility": "USA, Canada",
            "country": "United States",
            "work_mode": "Remote",
        }
        self.assertEqual(
            location_match_type(restricted, country="Canada"),
            "Remote — eligible in selected country",
        )
        self.assertEqual(location_match_type(restricted, country="Singapore"), "")
        emea_remote = {
            "provider": "Jobicy",
            "location": "Remote",
            "eligibility": "EMEA",
            "work_mode": "Remote",
        }
        self.assertEqual(
            location_match_type(emea_remote, country="United Arab Emirates"),
            "Remote — eligible in selected region",
        )
        worldwide = {
            "provider": "Jobicy",
            "location": "Anywhere",
            "eligibility": "Worldwide",
            "eligibility_status": WORLDWIDE_REMOTE,
            "work_mode": "Remote",
        }
        self.assertEqual(location_match_type(worldwide, country="India"), "")
        self.assertEqual(
            location_match_type(worldwide, country="India", include_worldwide_remote=True),
            "Remote — worldwide",
        )

    def test_selected_threshold_includes_every_qualifying_match(self):
        jobs = [{"match_score": score, "title": f"Role {score}"} for score in range(35, 91, 5)]
        for threshold in (40, 60, 75):
            with self.subTest(threshold=threshold):
                qualifying = filter_jobs(jobs, minimum_match=threshold)
                self.assertTrue(qualifying)
                self.assertTrue(all(job["match_score"] >= threshold for job in qualifying))
                self.assertEqual(len(qualifying), sum(
                    job["match_score"] >= threshold for job in jobs
                ))

    def test_incomplete_listing_evidence_does_not_create_a_numeric_match_score(self):
        matched = match_job(
            {"skills": [], "text": ""},
            {
                "title": "Engineer",
                "description": "",
                "location": "London",
                "country": "United Kingdom",
                "work_mode": "On-site",
                "location_match": "City / area",
            },
            target_job_description="Engineer",
            preferred_location="United Kingdom",
        )
        self.assertIsNone(matched["match_score"])
        self.assertEqual(matched["match_confidence"], "Low")

    @patch("services.live_jobs.service.fetch_jobicy_jobs")
    @patch("services.live_jobs.service.fetch_remotive_jobs")
    def test_one_provider_failure_does_not_discard_other_provider_results(
        self, remotive, jobicy
    ):
        PUBLIC_JOB_CACHE.clear()
        REMOTIVE_PUBLIC_CACHE.clear()
        jobicy.return_value = provider_result("Jobicy", jobs=[{
            "provider": "Jobicy", "id": "j-1", "title": "Public job",
            "company": "Example", "location": "Bengaluru, India", "country": "India",
            "work_mode": "Remote", "eligibility": "India",
            "eligibility_status": INDIA_ELIGIBLE, "description": "",
            "application_url": "https://jobicy.com/jobs/j-1", "source_url": "https://jobicy.com/jobs/j-1",
        }])
        remotive.return_value = provider_result(
            "Remotive", error=ProviderError("unavailable", "Remotive is unavailable.")
        )
        try:
            results = search_live_jobs(country="India", force_refresh=True)
        finally:
            PUBLIC_JOB_CACHE.clear()
            REMOTIVE_PUBLIC_CACHE.clear()
        self.assertEqual(len(results["jobs"]), 1)
        self.assertEqual([status["provider"] for status in results["providers"]],
                         ["Jobicy", "Remotive"])
        self.assertTrue(results["providers"][0]["ok"])
        self.assertFalse(results["providers"][1]["ok"])


class TestMatchingAndFilters(unittest.TestCase):
    def test_exact_and_partial_skill_matches_report_missing_requirements(self):
        result = match_job(
            {"skills": ["python", "SQL"], "text": "Python and SQL developer with 2 years experience"},
            {
                "title": "Python Developer",
                "description": "Python SQL Docker are required. " * 8,
                "required_skills": [],
                "tags": [],
            },
        )
        self.assertEqual(result["matched_skills"], ["python", "sql"])
        self.assertEqual(result["missing_skills"], ["docker"])
        self.assertIsNotNone(result["match_score"])
        self.assertLess(result["match_score"], 100)

    def test_java_does_not_partially_match_javascript(self):
        result = match_job(
            {"skills": ["java"], "text": "Java developer"},
            {
                "title": "JavaScript Developer",
                "description": "JavaScript and React are required. " * 8,
                "required_skills": [],
                "tags": [],
            },
        )
        self.assertNotIn("javascript", result["matched_skills"])
        self.assertIn("javascript", result["missing_skills"])

    def test_empty_or_incomplete_evidence_never_claims_full_match(self):
        empty_resume = match_job({"skills": [], "text": ""}, {
            "title": "Engineer", "description": "Python required.", "required_skills": [], "tags": [],
        })
        partial = match_job({"skills": ["python"], "text": "Python developer"}, {
            "title": "Python Developer", "description": "Python.", "required_skills": [], "tags": [],
        })
        self.assertNotEqual(empty_resume["match_score"], 100)
        self.assertEqual(partial["match_score"], 79)
        self.assertEqual(partial["match_confidence"], "Low")
        self.assertIn("Limited posting detail", partial["match_reason"])

    def test_explicit_experience_years_are_compared(self):
        result = match_job(
            {"skills": ["python"], "text": "Python developer with 1 year experience"},
            {
                "title": "Python Developer",
                "description": "Python developer with 3+ years of experience. " * 5,
                "required_skills": [],
                "tags": [],
            },
        )
        self.assertIn("3 in the posting", result["match_reason"])
        self.assertIn("1 in the resume", result["match_reason"])

    def test_target_description_distinguishes_related_roles_from_keyword_noise(self):
        resume = {
            "skills": ["Python", "SQL", "PyTorch"],
            "education": "B.Tech in Artificial Intelligence",
            "experience_years": 0,
            "text": "Machine learning projects using Python, SQL, and PyTorch.",
        }
        target = (
            "Machine Learning Engineer\n"
            "Python, SQL, and PyTorch are required. Bachelor's degree preferred."
        )
        related = match_job(resume, {
            "title": "Machine Learning Engineer",
            "description": "Python, SQL and PyTorch are required for machine learning projects.",
            "required_skills": [],
            "tags": [],
            "eligibility_status": INDIA_ELIGIBLE,
            "eligibility_label": "India Eligible",
        }, target_job_description=target, preferred_location="India")
        unrelated = match_job(resume, {
            "title": "Grocery Stock Clerk",
            "description": "Stock shelves, rotate products, and assist shoppers.",
            "required_skills": [],
            "tags": [],
            "eligibility_status": INDIA_ELIGIBLE,
            "eligibility_label": "India Eligible",
        }, target_job_description=target, preferred_location="India")
        self.assertGreater(related["match_score"], unrelated["match_score"])
        self.assertEqual(related["title_relevance"], 100)
        self.assertLessEqual(unrelated["match_score"], 40)

    def test_eligibility_categories_are_conservative_and_filterable(self):
        self.assertEqual(classify_eligibility("India", "", "Remote")[0], INDIA_ELIGIBLE)
        self.assertEqual(classify_eligibility("Worldwide", "", "Remote")[0], WORLDWIDE_REMOTE)
        self.assertEqual(classify_eligibility("United States only", "", "Remote")[0], REGION_RESTRICTED)
        self.assertEqual(classify_eligibility("Remote", "", "Remote")[0], ELIGIBILITY_UNCLEAR)

        jobs = [
            {"title": "India role", "location": "India", "work_mode": "Remote",
             "eligibility_status": INDIA_ELIGIBLE, "match_score": 60},
            {"title": "Global role", "location": "Worldwide", "work_mode": "Remote",
             "eligibility_status": WORLDWIDE_REMOTE, "match_score": 70},
            {"title": "US role", "location": "United States only", "work_mode": "Remote",
             "eligibility_status": REGION_RESTRICTED, "match_score": 90},
            {"title": "Unclear role", "location": "Remote", "work_mode": "Remote",
             "eligibility_status": ELIGIBILITY_UNCLEAR, "match_score": 80},
        ]
        self.assertEqual(
            [job["title"] for job in filter_jobs(jobs, eligibility_filter="India Eligible")],
            ["India role", "Global role"],
        )
        self.assertEqual(
            [job["title"] for job in filter_jobs(jobs, eligibility_filter="Region Restricted")],
            ["US role"],
        )
        self.assertEqual(
            [job["title"] for job in filter_jobs(jobs, eligibility_filter="Eligibility Unclear")],
            ["Unclear role"],
        )

    def test_filters_cover_location_type_experience_mode_search_and_sort(self):
        jobs = [
            {
                "provider": "Adzuna", "title": "Python Intern", "company": "Acme",
                "location": "Bengaluru, India", "country": "India", "eligibility": None,
                "work_mode": "Hybrid", "employment_type": "Internship", "experience_level": "Fresher",
                "description": "Python SQL tools", "required_skills": ["python"],
                "posted_date": "2026-12-20T00:00:00+00:00", "match_score": 70,
            },
            {
                "provider": "Jobicy", "title": "Junior Developer", "company": "Globex",
                "location": "Anywhere", "country": None, "eligibility": "Anywhere",
                "work_mode": "Remote", "employment_type": "Full-time", "experience_level": "Junior",
                "description": "Build Java services", "required_skills": ["java"],
                "posted_date": "2026-12-25T00:00:00+00:00", "match_score": 90,
            },
            {
                "provider": "Adzuna", "title": "Backend Developer", "company": "Other",
                "location": "Pune, India", "country": "India", "eligibility": None,
                "work_mode": "On-site", "employment_type": "Contract", "experience_level": "Entry-level",
                "description": "FastAPI and Python", "required_skills": ["fastapi"],
                "posted_date": "2026-12-22T00:00:00+00:00", "match_score": 85,
            },
        ]
        self.assertEqual(len(filter_jobs(jobs, location_scope="India")), 3)
        self.assertEqual(len(filter_jobs(jobs, location_scope="Worldwide remote")), 1)
        self.assertEqual(len(filter_jobs(jobs, employment_type="Internship")), 1)
        self.assertEqual(len(filter_jobs(jobs, experience_level="Fresher")), 1)
        self.assertEqual(len(filter_jobs(jobs, experience_level="Junior")), 1)
        self.assertEqual(len(filter_jobs(jobs, work_mode="On-site")), 1)
        self.assertEqual(len(filter_jobs(jobs, keyword="Acme")), 1)
        self.assertEqual(len(filter_jobs(jobs, keyword="python,java")), 3)
        self.assertEqual(filter_jobs(jobs, sort_by="Newest first")[0]["company"], "Globex")
        self.assertEqual(filter_jobs(jobs)[0]["match_score"], 85)

    def test_deduplication_is_conservative_and_preserves_provider_attribution(self):
        first = {
            "provider": "Adzuna", "id": "a1", "title": "Python Developer",
            "company": "Exact Co", "location": "Bengaluru, India",
            "application_url": "https://adzuna.in/jobs/1", "source_url": "https://adzuna.in/jobs/1",
            "description": "Short",
        }
        duplicate = {
            "provider": "Jobicy", "id": "j1", "title": "Python Developer",
            "company": "Exact Co", "location": "Bengaluru, India",
            "application_url": "https://jobicy.com/jobs/1", "source_url": "https://jobicy.com/jobs/1",
            "description": "A more complete description.",
        }
        distinct_location = dict(duplicate, id="j2", location="Delhi, India")
        results = deduplicate_jobs([first, duplicate, distinct_location])
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["providers"], ["Adzuna", "Jobicy"])
        self.assertEqual(len(results[0]["source_links"]), 2)
        self.assertEqual(results[0]["description"], duplicate["description"])


if __name__ == "__main__":
    unittest.main()
