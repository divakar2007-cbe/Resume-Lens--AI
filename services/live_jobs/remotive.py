"""Adapter for ResumeLens's existing public Remotive integration."""
from services.recommender import fetch_live_jobs

from .base import ProviderError, provider_result
from .normalizer import normalize_remotive


def fetch_remotive_jobs(keyword="", location="", employment_type="", timeout=8):
    payload = fetch_live_jobs(
        role=keyword,
        location="",
        employment_type=employment_type,
        limit=None,
        timeout=timeout,
    )
    if not payload.get("ok"):
        error = ProviderError("unavailable", payload.get("error") or "Remotive is currently unavailable.")
        return provider_result("Remotive", error=error)
    jobs = [job for raw in payload.get("jobs", []) if (job := normalize_remotive(raw))]
    return provider_result("Remotive", jobs=jobs)
