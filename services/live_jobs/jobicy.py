"""Public Jobicy remote-jobs API integration."""
from .base import ProviderError, fetch_json, provider_result
from .normalizer import normalize_jobicy

ENDPOINT = "https://jobicy.com/api/jobs"
MAX_RESULTS = 100
LEVEL_SLUGS = {
    "Fresher": "entry-level",
    "Entry-level": "entry-level",
    "Junior": "junior",
}
TYPE_SLUGS = {
    "Internship": "internship",
    "Full-time": "full-time",
    "Part-time": "part-time",
    "Contract": "contract",
}


def fetch_jobicy_jobs(keyword="", geo="", employment_type="", experience_level="", timeout=8):
    keyword = keyword.strip()[:140]
    jobs = []
    seen_cursors = set()
    seen_ids = set()
    cursor = None
    while True:
        params = {"count": MAX_RESULTS, "order": "newest"}
        if len(keyword) >= 2:
            params["tag"] = keyword
        if geo:
            params["geo"] = geo
        if employment_type in TYPE_SLUGS:
            params["type"] = TYPE_SLUGS[employment_type]
        if experience_level in LEVEL_SLUGS:
            params["level"] = LEVEL_SLUGS[experience_level]
        if cursor:
            params["cursor"] = cursor

        try:
            payload = fetch_json("Jobicy", ENDPOINT, params, timeout=timeout)
        except ProviderError as error:
            return provider_result("Jobicy", jobs=jobs, error=error)

        if (not isinstance(payload, dict) or payload.get("success") is False
                or not isinstance(payload.get("jobs"), list)):
            error = ProviderError("invalid_response", "Jobicy returned an invalid jobs response.")
            return provider_result("Jobicy", jobs=jobs, error=error)

        page_jobs = [
            job for raw in payload["jobs"]
            if (job := normalize_jobicy(raw))
            and str(job.get("id") or job.get("application_url")) not in seen_ids
        ]
        if not page_jobs and payload["jobs"]:
            error = ProviderError(
                "pagination_stopped",
                "Jobicy repeated a previous page; additional pages were not loaded.",
            )
            return provider_result("Jobicy", jobs=jobs, error=error)
        jobs.extend(page_jobs)
        seen_ids.update(str(job.get("id") or job.get("application_url")) for job in page_jobs)

        next_cursor = payload.get("nextCursor")
        if not payload.get("hasMore") or not next_cursor:
            break
        if next_cursor in seen_cursors:
            error = ProviderError(
                "pagination_stopped",
                "Jobicy repeated a pagination cursor; additional pages were not loaded.",
            )
            return provider_result("Jobicy", jobs=jobs, error=error)
        seen_cursors.add(next_cursor)
        cursor = next_cursor

    return provider_result("Jobicy", jobs=jobs)
