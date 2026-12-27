"""Official Adzuna job-search API integration for supported countries."""
from .base import ProviderError, fetch_json, provider_result
from .location import ADZUNA_COUNTRY_CODES, canonical_country
from .normalizer import normalize_adzuna

ENDPOINT = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
MAX_RESULTS = 50


def fetch_adzuna_jobs(keyword="", location="", employment_type="", app_id="", app_key="",
                      timeout=8, country="in"):
    if not app_id or not app_key:
        error = ProviderError(
            "not_configured",
            "Adzuna is not configured. Add ADZUNA_APP_ID and ADZUNA_APP_KEY to server secrets.",
        )
        return provider_result("Adzuna", error=error, configured=False)

    country = str(country or "in").strip().lower()
    country_name = next(
        (name.title() for name, code in ADZUNA_COUNTRY_CODES.items() if code == country),
        canonical_country(country),
    )
    jobs = []
    seen_ids = set()
    page = 1
    while True:
        params = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": MAX_RESULTS,
            "content-type": "application/json",
            "sort_by": "date",
        }
        if keyword.strip():
            params["what"] = keyword.strip()[:140]
        if location.strip():
            params["where"] = location.strip()[:100]
        if employment_type == "Full-time":
            params["full_time"] = 1
        elif employment_type == "Part-time":
            params["part_time"] = 1
        elif employment_type == "Contract":
            params["contract"] = 1

        try:
            payload = fetch_json(
                "Adzuna",
                ENDPOINT.format(country=country, page=page),
                params,
                timeout=timeout,
            )
        except ProviderError as error:
            return provider_result("Adzuna", jobs=jobs, error=error)

        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            error = ProviderError("invalid_response", "Adzuna returned an invalid jobs response.")
            return provider_result("Adzuna", jobs=jobs, error=error)

        page_results = payload["results"]
        normalized = [
            job for raw in page_results
            if (job := normalize_adzuna(raw, default_country=country_name))
        ]
        fresh_jobs = [
            job for job in normalized
            if str(job.get("id") or job.get("application_url")) not in seen_ids
        ]
        if not fresh_jobs and page_results:
            error = ProviderError(
                "pagination_stopped",
                "Adzuna repeated a previous page; additional pages were not loaded.",
            )
            return provider_result("Adzuna", jobs=jobs, error=error)
        for job in fresh_jobs:
            seen_ids.add(str(job.get("id") or job.get("application_url")))
        jobs.extend(fresh_jobs)

        total = payload.get("count")
        if not page_results or len(page_results) < MAX_RESULTS:
            break
        if isinstance(total, int) and page * MAX_RESULTS >= total:
            break
        page += 1

    return provider_result("Adzuna", jobs=jobs)
