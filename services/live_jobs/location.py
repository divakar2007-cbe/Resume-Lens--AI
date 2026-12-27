"""Provider location capabilities and conservative result-location matching."""
import re

from .eligibility import WORLDWIDE_REMOTE

_COUNTRIES = {
    "us": "United States",
    "usa": "United States",
    "u.s.": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom",
    "gb": "United Kingdom",
    "uae": "United Arab Emirates",
    "u.a.e.": "United Arab Emirates",
    "turkey": "Türkiye",
    "czech republic": "Czechia",
    "south korea": "South Korea",
    "new zealand": "New Zealand",
    "hong kong": "Hong Kong",
}

ADZUNA_COUNTRY_CODES = {
    "australia": "au", "austria": "at", "belgium": "be", "brazil": "br",
    "canada": "ca", "switzerland": "ch", "germany": "de", "spain": "es",
    "france": "fr", "united kingdom": "gb", "india": "in", "italy": "it",
    "mexico": "mx", "netherlands": "nl", "new zealand": "nz", "poland": "pl",
    "russia": "ru", "singapore": "sg", "united states": "us", "south africa": "za",
}

JOBICY_GEOS = {
    "apac", "emea", "latam", "anywhere", "argentina", "australia", "austria",
    "belgium", "brazil", "bulgaria", "canada", "china", "costa-rica", "croatia",
    "cyprus", "czechia", "denmark", "estonia", "europe", "finland", "france",
    "germany", "greece", "hong-kong", "hungary", "ireland", "israel", "italy",
    "japan", "latvia", "lithuania", "malaysia", "mexico", "netherlands",
    "new-zealand", "norway", "philippines", "poland", "portugal", "romania",
    "serbia", "singapore", "slovakia", "slovenia", "south-korea", "spain",
    "sweden", "switzerland", "thailand", "turkiye", "united-arab-emirates",
    "uk", "ukraine", "usa", "vietnam",
}

_EUROPE = {
    "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czechia", "Denmark",
    "Estonia", "Finland", "France", "Germany", "Greece", "Hungary", "Ireland",
    "Italy", "Latvia", "Lithuania", "Netherlands", "Norway", "Poland", "Portugal",
    "Romania", "Serbia", "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland",
    "Türkiye", "Ukraine", "United Kingdom",
}
_EMEA = _EUROPE | {
    "Egypt", "Israel", "Kenya", "Nigeria", "Saudi Arabia",
    "South Africa", "United Arab Emirates",
}
_APAC = {
    "Australia", "China", "Hong Kong", "India", "Japan", "Malaysia", "New Zealand",
    "Philippines", "Singapore", "South Korea", "Thailand", "Vietnam",
}
_WORLDWIDE = re.compile(
    r"\b(?:worldwide|anywhere(?: in the world)?|global(?:ly)?|all countries)\b",
    re.I,
)


def canonical_country(value):
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    folded = text.casefold()
    return _COUNTRIES.get(folded, text.title())


def country_from_location(value):
    """Recognize common country names/aliases at the end of a full location."""
    known = {name.casefold() for name in ADZUNA_COUNTRY_CODES}
    known.update({
        "united arab emirates", "türkiye", "czechia", "japan", "china", "hong kong",
        "malaysia", "philippines", "south korea", "thailand", "vietnam", "israel",
        "ireland", "greece", "hungary", "romania", "portugal", "serbia", "slovakia",
        "slovenia", "bulgaria", "croatia", "cyprus", "denmark", "estonia", "finland",
        "latvia", "lithuania", "norway", "sweden", "ukraine", "argentina", "costa rica",
    })
    for part in reversed([piece.strip() for piece in str(value or "").split(",")]):
        canonical = canonical_country(part)
        if canonical.casefold() in known:
            return canonical
    return ""


def adzuna_country_code(country):
    canonical = canonical_country(country).casefold()
    return ADZUNA_COUNTRY_CODES.get(canonical)


def provider_location_query(city="", region="", country=""):
    city = str(city or "").strip()
    region = str(region or "").strip()
    country = canonical_country(country)
    if city and canonical_country(city) == country:
        city = ""
    if region and canonical_country(region) == country:
        region = ""
    if city and "," in city and not region:
        parts = [part.strip() for part in city.split(",") if part.strip()]
        if country and parts and canonical_country(parts[-1]) == country:
            parts.pop()
        return ", ".join(parts)
    return ", ".join(value for value in (city, region) if value)


def jobicy_geo_slug(country):
    canonical = canonical_country(country).casefold()
    slug = canonical.replace(" ", "-")
    if slug == "united-states":
        slug = "usa"
    elif slug == "united-kingdom":
        slug = "uk"
    elif slug == "united-arab-emirates":
        slug = "united-arab-emirates"
    elif canonical == "türkiye":
        slug = "turkiye"
    return slug if slug in JOBICY_GEOS else ""


def _contains(value, phrase):
    value = str(value or "").casefold()
    phrase = str(phrase or "").casefold()
    return bool(phrase and phrase in value)


def _remote_eligibility_match(job, country, region, include_worldwide_remote):
    evidence = " ".join(str(job.get(key) or "") for key in (
        "eligibility_evidence", "eligibility", "location", "country",
    ))
    if job.get("eligibility_status") == WORLDWIDE_REMOTE or _WORLDWIDE.search(evidence):
        return "Remote — worldwide" if include_worldwide_remote else ""
    if not country:
        if region and _contains(evidence, region):
            return "Remote — eligible in selected region"
        return ""
    aliases = [country]
    aliases.extend(alias for alias, canonical in _COUNTRIES.items() if canonical == country)
    if any(_contains(evidence, alias) for alias in aliases):
        return "Remote — eligible in selected country"
    folded = evidence.casefold()
    if country in _EUROPE and re.search(r"\b(?:europe|emea)\b", folded):
        return "Remote — eligible in selected region"
    if country in _EMEA and re.search(r"\bemea\b", folded):
        return "Remote — eligible in selected region"
    if country in _APAC and re.search(r"\bapac\b", folded):
        return "Remote — eligible in selected region"
    return ""


def location_match_type(job, country="", region="", city="", include_worldwide_remote=False):
    """Return a display category if the provider listing matches the request."""
    country = canonical_country(country)
    city = str(city or "").strip()
    region = str(region or "").strip()
    if not any((country, region, city)):
        if str(job.get("work_mode") or "").casefold() == "remote" and (
                job.get("eligibility_status") == WORLDWIDE_REMOTE
                or _WORLDWIDE.search(" ".join(str(job.get(key) or "") for key in (
                    "eligibility_evidence", "eligibility", "location")))):
            return "Remote — worldwide"
        return "Unrestricted search"

    location = str(job.get("location") or "")
    remote = str(job.get("work_mode") or "").casefold() == "remote"

    if remote:
        remote_match = _remote_eligibility_match(
            job, country, region, include_worldwide_remote
        )
        if remote_match:
            return remote_match
        if _WORLDWIDE.search(" ".join(str(job.get(key) or "") for key in (
                "eligibility_evidence", "eligibility", "location"))):
            return ""

    if city and _contains(location, city):
        return "Remote — city/area eligibility" if remote else "City / area"
    if region and _contains(location, region):
        return "Remote — region eligibility" if remote else "Selected region"

    job_country = canonical_country(job.get("country"))
    if country and (job_country == country or _contains(location, country)):
        return "Remote — eligible in selected country" if remote else "Elsewhere in selected country"

    if job.get("provider") == "Adzuna":
        if country and job_country and job_country != country:
            return ""
        if country:
            return "Nearby / provider-matched location"
        return "Provider-matched location"

    if not any((country, region, city)):
        return "Unrestricted search"
    return ""


def matches_location(job, country="", region="", city="", include_worldwide_remote=False):
    return bool(location_match_type(
        job, country, region, city, include_worldwide_remote
    ))
