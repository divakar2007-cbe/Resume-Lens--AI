"""Convert provider payloads to a safe, common public-job representation."""
import ipaddress
import math
import re
from datetime import date, datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit

from .eligibility import ELIGIBILITY_LABELS, classify_eligibility
from .location import country_from_location

_COUNTRY_CURRENCIES = {
    "Australia": "AUD",
    "Austria": "EUR",
    "Belgium": "EUR",
    "Brazil": "BRL",
    "Canada": "CAD",
    "Switzerland": "CHF",
    "Germany": "EUR",
    "Spain": "EUR",
    "France": "EUR",
    "United Kingdom": "GBP",
    "India": "INR",
    "Italy": "EUR",
    "Mexico": "MXN",
    "Netherlands": "EUR",
    "New Zealand": "NZD",
    "Poland": "PLN",
    "Russia": "RUB",
    "Singapore": "SGD",
    "United States": "USD",
    "South Africa": "ZAR",
}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style"}:
            self.skip_depth += 1
        elif tag.lower() in {"p", "br", "li", "div", "h1", "h2", "h3"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style"} and self.skip_depth:
            self.skip_depth -= 1
        elif tag.lower() in {"p", "li", "div", "h1", "h2", "h3"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def plain_text(value, limit=12000):
    if value is None:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(str(value))
        parser.close()
        text = " ".join(parser.parts)
    except (ValueError, AssertionError):
        text = str(value)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def safe_https_url(value):
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        return None
    try:
        parsed = urlsplit(value.strip())
        hostname = (parsed.hostname or "").lower()
        if (parsed.scheme.lower() != "https" or not hostname or parsed.username or parsed.password
                or parsed.port not in (None, 443) or hostname == "localhost" or hostname.endswith(".local")):
            return None
        try:
            address = ipaddress.ip_address(hostname)
            if not address.is_global:
                return None
        except ValueError:
            pass
        return parsed.geturl()
    except ValueError:
        return None


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _date(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return parsed.isoformat()
        except ValueError:
            return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def _first(value):
    if isinstance(value, list):
        return next((str(item).strip() for item in value if item), "")
    return str(value).strip() if value is not None else ""


def _canonical_type(value):
    text = _first(value).lower().replace("_", "-").replace(" ", "-")
    if "intern" in text:
        return "Internship"
    if "part-time" in text or "parttime" in text:
        return "Part-time"
    if "full-time" in text or "fulltime" in text:
        return "Full-time"
    if "contract" in text:
        return "Contract"
    return _first(value) or None


def _experience_level(*values):
    text = " ".join(value for value in values if value).lower().replace("_", "-")
    if re.search(r"\bfresher\b|\bnew[- ]grad(?:uate)?\b|\brecent graduate\b", text):
        return "Fresher"
    if re.search(r"\bentry[- ]level\b|\bgraduate role\b", text):
        return "Entry-level"
    if re.search(r"\bjunior\b|\bjr\.?\b", text):
        return "Junior"
    if re.search(r"\bmid(?:weight|level)\b", text):
        return "Mid-level"
    if re.search(r"\bsenior\b|\bsr\.?\b", text):
        return "Senior"
    return None


def _work_mode(*values, is_remote=False):
    text = " ".join(value for value in values if value).lower()
    if is_remote or re.search(r"\bremote\b|\bwork from home\b|\bwfh\b", text):
        return "Remote"
    if re.search(r"\bhybrid\b", text):
        return "Hybrid"
    if re.search(r"\bon[- ]?site\b|\bin[- ]office\b", text):
        return "On-site"
    return None


def _country(location, default=None):
    text = (location or "").strip().lower()
    return country_from_location(text) or default


def _stable_id(provider, source_id, application_url):
    if source_id is not None and str(source_id).strip():
        return str(source_id).strip()
    return application_url


def _salary(raw_min, raw_max, raw_currency=None, default_currency=None):
    minimum, maximum = _number(raw_min), _number(raw_max)
    currency = str(raw_currency).strip().upper() if raw_currency else default_currency
    if not currency or not re.fullmatch(r"[A-Z]{3}", currency):
        currency = None
    return minimum, maximum, currency


def normalize_adzuna(item, default_country="India"):
    if not isinstance(item, dict):
        return None
    location_data = item.get("location") or {}
    location = plain_text(location_data.get("display_name") if isinstance(location_data, dict) else location_data)
    title = plain_text(item.get("title"))
    company_data = item.get("company") or {}
    company = plain_text(company_data.get("display_name") if isinstance(company_data, dict) else company_data)
    raw_url = item.get("redirect_url")
    try:
        parsed_url = urlsplit(raw_url) if isinstance(raw_url, str) else None
        hostname = (parsed_url.hostname or "").lower() if parsed_url else ""
        trusted_adzuna_hosts = {"adzuna.in", "adzuna.com", "adzuna.co.in", "adzuna.co.uk"}
        if (parsed_url and parsed_url.scheme.lower() == "http"
                and (hostname in trusted_adzuna_hosts
                     or hostname.endswith((".adzuna.in", ".adzuna.com", ".adzuna.co.in", ".adzuna.co.uk")))):
            raw_url = urlunsplit(("https", parsed_url.netloc, parsed_url.path,
                                  parsed_url.query, parsed_url.fragment))
    except ValueError:
        raw_url = None
    application_url = safe_https_url(raw_url)
    if not title or not application_url:
        return None
    description = plain_text(item.get("description"))
    contract_time = item.get("contract_time")
    contract_type = item.get("contract_type")
    employment = _canonical_type(contract_time or contract_type)
    country = _country(location, default_country)
    minimum, maximum, currency = _salary(
        item.get("salary_min"),
        item.get("salary_max"),
        default_currency=_COUNTRY_CURRENCIES.get(country),
    )
    if minimum is None and maximum is None:
        currency = None
    work_mode = _work_mode(title, description)
    eligibility_status, eligibility_evidence = classify_eligibility(location, description, work_mode)
    return {
        "id": _stable_id("Adzuna", item.get("id"), application_url),
        "provider": "Adzuna",
        "title": title,
        "company": company or "Company not provided",
        "description": description,
        "location": location or "Location not provided",
        "country": country,
        "eligibility": None,
        "eligibility_status": eligibility_status,
        "eligibility_label": ELIGIBILITY_LABELS[eligibility_status],
        "eligibility_evidence": eligibility_evidence,
        "work_mode": work_mode,
        "employment_type": employment,
        "experience_level": _experience_level(title, description),
        "salary_min": minimum,
        "salary_max": maximum,
        "currency": currency,
        "salary_period": None,
        "posted_date": _date(item.get("created")),
        "application_url": application_url,
        "source_url": application_url,
        "required_skills": [],
        "tags": [],
    }


def normalize_jobicy(item):
    if not isinstance(item, dict):
        return None
    title = plain_text(item.get("jobTitle"))
    application_url = safe_https_url(item.get("url"))
    if not title or not application_url:
        return None
    location = plain_text(item.get("jobGeo")) or "Eligibility not provided"
    description = plain_text(item.get("jobDescription") or item.get("jobExcerpt"))
    minimum, maximum, currency = _salary(
        item.get("salaryMin"), item.get("salaryMax"), item.get("salaryCurrency")
    )
    level = _experience_level(
        _first(item.get("jobLevelSlugs")), plain_text(item.get("jobLevel")), title
    )
    types = item.get("jobType") or item.get("jobTypeSlugs")
    industry = item.get("jobIndustry") or []
    eligibility_status, eligibility_evidence = classify_eligibility(location, description, "Remote")
    return {
        "id": _stable_id("Jobicy", item.get("id"), application_url),
        "provider": "Jobicy",
        "title": title,
        "company": plain_text(item.get("companyName")) or "Company not provided",
        "description": description,
        "location": location,
        "country": _country(location),
        "eligibility": location,
        "eligibility_status": eligibility_status,
        "eligibility_label": ELIGIBILITY_LABELS[eligibility_status],
        "eligibility_evidence": eligibility_evidence,
        "work_mode": "Remote",
        "employment_type": _canonical_type(types),
        "experience_level": level,
        "salary_min": minimum,
        "salary_max": maximum,
        "currency": currency,
        "salary_period": plain_text(item.get("salaryPeriod")) or None,
        "posted_date": _date(item.get("pubDate")),
        "application_url": application_url,
        "source_url": application_url,
        "required_skills": [],
        "tags": [plain_text(tag) for tag in industry if plain_text(tag)],
    }


def normalize_remotive(item):
    if not isinstance(item, dict):
        return None
    title = plain_text(item.get("title"))
    application_url = safe_https_url(item.get("application_url") or item.get("url"))
    if not title or not application_url:
        return None
    location = plain_text(item.get("candidate_required_location") or item.get("location")) or "Location not provided"
    description = plain_text(item.get("description"))
    tags = item.get("required_skills") or item.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    eligibility_status, eligibility_evidence = classify_eligibility(location, description, "Remote")
    return {
        "id": _stable_id("Remotive", item.get("id"), application_url),
        "provider": "Remotive",
        "title": title,
        "company": plain_text(item.get("company")) or "Company not provided",
        "description": description,
        "location": location,
        "country": _country(location),
        "eligibility": location,
        "eligibility_status": eligibility_status,
        "eligibility_label": ELIGIBILITY_LABELS[eligibility_status],
        "eligibility_evidence": eligibility_evidence,
        "work_mode": "Remote",
        "employment_type": _canonical_type(item.get("employment_type")),
        "experience_level": _experience_level(title, description),
        "salary_min": None,
        "salary_max": None,
        "currency": None,
        "salary_period": None,
        "posted_date": _date(item.get("posting_date")),
        "application_url": application_url,
        "source_url": application_url,
        "required_skills": [],
        "tags": [plain_text(tag) for tag in tags if plain_text(tag)],
    }
