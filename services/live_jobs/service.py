"""Provider orchestration, conservative deduplication and local result filters."""
import re
from urllib.parse import urlsplit, urlunsplit

from .base import provider_result
from .cache import PUBLIC_JOB_CACHE, REMOTIVE_PUBLIC_CACHE
from .eligibility import (
    ELIGIBILITY_UNCLEAR,
    INDIA_ELIGIBLE,
    REGION_RESTRICTED,
    WORLDWIDE_REMOTE,
    classify_eligibility,
)
from .jobicy import fetch_jobicy_jobs
from .location import (
    country_from_location,
    jobicy_geo_slug,
    location_match_type,
)
from .remotive import fetch_remotive_jobs

_MISSING_VALUES = {
    "", "unknown", "not provided", "company not provided", "location not provided",
    "eligibility not provided",
}


def _cache_call(provider, params, fetch, force_refresh):
    key = (provider, tuple(sorted(params.items())))
    return PUBLIC_JOB_CACHE.get_or_fetch(key, fetch, force_refresh=force_refresh)


def search_live_jobs(keyword="", location_scope="All locations", city="", employment_type="",
                     experience_level="", force_refresh=False,
                     country="", region="", include_worldwide_remote=False):
    """Fetch public listings independently; one provider failure never stops others."""
    keyword = str(keyword or "").strip()[:140]
    country = str(country or "").strip()[:100]
    region = str(region or "").strip()[:100]
    city = str(city or "").strip()[:100]
    if not country and location_scope == "India":
        country = "India"
    if not country:
        country = country_from_location(", ".join(value for value in (city, region) if value))
    statuses = []
    jobs = []

    geo = jobicy_geo_slug(country)
    jobicy_params = {
        "keyword": keyword,
        "geo": geo,
        "employment_type": employment_type,
        "experience_level": experience_level,
    }
    jobicy = _cache_call(
        "Jobicy",
        jobicy_params,
        lambda: fetch_jobicy_jobs(
            keyword, geo=geo, employment_type=employment_type,
            experience_level=experience_level,
        ),
        force_refresh,
    )
    if any((country, region, city)) and not geo:
        jobicy = dict(jobicy)
        jobicy["location_note"] = (
                "Jobicy has no country geo filter for this location; its remote feed was "
                "checked for explicit location eligibility."
            )
    elif geo and (region or city):
        jobicy = dict(jobicy)
        jobicy["location_note"] = (
            "Jobicy filters remote listings by country, not city or region; each result's "
            "location eligibility was checked."
        )
    statuses.append(jobicy)
    jobs.extend(jobicy["jobs"])

    remotive_params = {
        "keyword": keyword,
        "employment_type": employment_type,
    }
    remotive_key = ("Remotive", tuple(sorted(remotive_params.items())))
    # Remotive asks API clients to keep public-feed requests infrequent.
    remotive = REMOTIVE_PUBLIC_CACHE.get_or_fetch(
        remotive_key,
        lambda: fetch_remotive_jobs(keyword, "", employment_type),
    )
    remotive = dict(remotive)
    remotive["location_note"] = (
        "Remotive's public API has no city/country query filter; remote listing eligibility "
        "was checked against the selected location."
    )
    statuses.append(remotive)
    jobs.extend(remotive["jobs"])

    matched_jobs = []
    for job in deduplicate_jobs(jobs):
        location_match = location_match_type(
            job, country, region, city, include_worldwide_remote
        )
        if location_match:
            job["location_match"] = location_match
            matched_jobs.append(job)
    return {"providers": statuses, "jobs": matched_jobs}


def _normalized_key(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _canonical_url(value):
    try:
        parsed = urlsplit(value or "")
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = parsed.path.rstrip("/")
        return urlunsplit(("https", host, path, "", "")) if host else ""
    except ValueError:
        return ""


def _merge_duplicate(existing, incoming):
    sources = list(existing.get("source_links", []))
    for candidate in incoming.get("source_links", []):
        if candidate not in sources:
            sources.append(candidate)
    if not sources:
        for job in (existing, incoming):
            source_link = {
                "provider": job.get("provider", ""),
                "url": job.get("source_url") or job.get("application_url") or "",
            }
            if source_link["url"] and source_link not in sources:
                sources.append(source_link)
    existing["source_links"] = sources
    providers = list(existing.get("providers", [existing.get("provider")]))
    if incoming.get("provider") not in providers:
        providers.append(incoming.get("provider"))
    existing["providers"] = [provider for provider in providers if provider]
    if len(incoming.get("description", "")) > len(existing.get("description", "")):
        existing["description"] = incoming["description"]
    for field in ("salary_min", "salary_max", "currency", "posted_date", "employment_type",
                  "experience_level", "work_mode"):
        if existing.get(field) in (None, "") and incoming.get(field) not in (None, ""):
            existing[field] = incoming[field]
    if (existing.get("eligibility_status") in (None, ELIGIBILITY_UNCLEAR)
            and incoming.get("eligibility_status") not in (None, ELIGIBILITY_UNCLEAR)):
        for field in ("eligibility_status", "eligibility_label", "eligibility_evidence", "eligibility"):
            existing[field] = incoming.get(field)


def _eligibility_status(job):
    status = job.get("eligibility_status")
    if status:
        return status
    status, _ = classify_eligibility(
        job.get("eligibility") or job.get("location"),
        job.get("description"),
        job.get("work_mode"),
    )
    return status


def deduplicate_jobs(jobs):
    """Merge only stable-ID duplicates or exact title/company/location matches."""
    result = []
    by_provider_id = {}
    by_listing_details = {}
    for raw_job in jobs:
        job = dict(raw_job)
        if not job.get("source_links"):
            source_url = job.get("source_url") or job.get("application_url") or ""
            job["source_links"] = [{
                "provider": job.get("provider", ""),
                "url": source_url,
            }] if source_url else []
        provider_id = (job.get("provider"), str(job.get("id") or ""))
        detail_key = (
            _normalized_key(job.get("title")),
            _normalized_key(job.get("company")),
            _normalized_key(job.get("location")),
        )
        url_key = _canonical_url(job.get("source_url") or job.get("application_url"))
        missing_location = detail_key[2] in _MISSING_VALUES
        duplicate_index = by_provider_id.get(provider_id) if provider_id[1] else None
        missing_company = detail_key[1] in _MISSING_VALUES
        if duplicate_index is None and all(detail_key[:2]) and not missing_location and not missing_company:
            duplicate_index = by_listing_details.get(detail_key)
        if duplicate_index is None and url_key:
            duplicate_index = next(
                (index for index, existing in enumerate(result)
                 if _canonical_url(existing.get("source_url") or existing.get("application_url")) == url_key),
                None,
            )
        if duplicate_index is not None:
            _merge_duplicate(result[duplicate_index], job)
            if provider_id[1]:
                by_provider_id.setdefault(provider_id, duplicate_index)
            if all(detail_key[:2]) and not missing_location and not missing_company:
                by_listing_details.setdefault(detail_key, duplicate_index)
            continue

        job["source_links"] = [{
            "provider": job.get("provider", ""),
            "url": job.get("source_url") or job.get("application_url") or "",
        }] if (job.get("source_url") or job.get("application_url")) else []
        job["providers"] = [job.get("provider")] if job.get("provider") else []
        index = len(result)
        result.append(job)
        if provider_id[1]:
            by_provider_id.setdefault(provider_id, index)
        if all(detail_key[:2]) and not missing_location and not missing_company:
            by_listing_details.setdefault(detail_key, index)
    return result


def _matches_location(job, scope):
    if scope in {"All locations", "All locations / eligibility"}:
        return True
    if scope == "India":
        return _eligibility_status(job) in {INDIA_ELIGIBLE, WORLDWIDE_REMOTE}
    if scope == "Worldwide remote":
        return _eligibility_status(job) == WORLDWIDE_REMOTE
    return True


def _matches_experience(job, level):
    if level == "All":
        return True
    job_level = (job.get("experience_level") or "").lower()
    text = " ".join((job.get("title") or "", job.get("description") or "")).lower()
    if level == "Fresher":
        return job_level == "fresher" or bool(re.search(r"\bfresher\b|\bnew[- ]grad(?:uate)?\b", text))
    if level == "Entry-level":
        return job_level == "entry-level" or bool(
            re.search(r"\bentry[- ]level\b|\bgraduate role\b|\bnew[- ]grad", text)
        )
    return job_level == level.lower() or bool(re.search(r"\bjunior\b|\bjr\.?\b", text))


def filter_jobs(jobs, location_scope="All locations", city="", employment_type="All",
                experience_level="All", work_mode="All", keyword="", minimum_match=0,
                sort_by="Best resume match", eligibility_filter="All"):
    needle = str(keyword or "").strip().lower()
    city = str(city or "").strip().lower()
    output = []
    for job in jobs:
        if not _matches_location(job, location_scope):
            continue
        eligibility = _eligibility_status(job)
        if eligibility_filter == "India Eligible" and eligibility not in {
            INDIA_ELIGIBLE, WORLDWIDE_REMOTE
        }:
            continue
        if eligibility_filter == "Worldwide Remote" and eligibility != WORLDWIDE_REMOTE:
            continue
        if eligibility_filter == "Region Restricted" and eligibility != REGION_RESTRICTED:
            continue
        if eligibility_filter == "Eligibility Unclear" and eligibility != ELIGIBILITY_UNCLEAR:
            continue
        if city and city not in (job.get("location") or "").lower():
            if "anywhere" not in (job.get("eligibility") or "").lower():
                continue
        if employment_type != "All" and (job.get("employment_type") or "").lower() != employment_type.lower():
            continue
        if not _matches_experience(job, experience_level):
            continue
        if work_mode != "All" and (job.get("work_mode") or "").lower() != work_mode.lower():
            continue
        if needle:
            search_terms = [term.strip() for term in needle.split(",") if term.strip()]
            searchable = " ".join([
                str(job.get("title") or ""),
                str(job.get("company") or ""),
                str(job.get("description") or ""),
                " ".join(job.get("required_skills") or []),
                " ".join(job.get("tags") or []),
            ]).lower()
            if not any(term in searchable for term in search_terms):
                continue
        score = job.get("match_score")
        if minimum_match and (score is None or score < minimum_match):
            continue
        output.append(job)

    if sort_by == "Newest first":
        output.sort(key=lambda job: job.get("posted_date") or "", reverse=True)
    else:
        eligibility_priority = {
            INDIA_ELIGIBLE: 0,
            WORLDWIDE_REMOTE: 1,
            ELIGIBILITY_UNCLEAR: 2,
            REGION_RESTRICTED: 3,
        }
        output.sort(key=lambda job: (
            eligibility_priority.get(_eligibility_status(job), 2),
            -(job.get("match_score") if job.get("match_score") is not None else -1),
        ))
    return output
