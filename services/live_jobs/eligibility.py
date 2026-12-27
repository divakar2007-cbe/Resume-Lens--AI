"""Conservative applicant-location eligibility classification."""
import re

WORLDWIDE_REMOTE = "worldwide_remote"
INDIA_ELIGIBLE = "india_eligible"
REGION_RESTRICTED = "region_restricted"
ELIGIBILITY_UNCLEAR = "eligibility_unclear"

ELIGIBILITY_LABELS = {
    WORLDWIDE_REMOTE: "Worldwide Remote",
    INDIA_ELIGIBLE: "India Eligible",
    REGION_RESTRICTED: "Region Restricted",
    ELIGIBILITY_UNCLEAR: "Eligibility unclear – verify with employer",
}

_RESTRICTED = re.compile(
    r"\b(?:"
    r"(?:us|usa|u\.s\.|u\.s\.a\.|united states|canada|uk|u\.k\.|united kingdom|"
    r"australia|new zealand|europe|emea|apac|north america)"
    r"(?:[- ]based)?\s+(?:only|residents? only|citizens? only)|"
    r"only\s+(?:for\s+)?(?:us|usa|u\.s\.|united states|canada|uk|united kingdom|"
    r"australia|new zealand|europe|emea|apac|north america)\b|"
    r"(?:must|need to|requires? applicants? to)\s+be\s+(?:based|located|resident)\s+"
    r"in\s+(?:the\s+)?(?:us|usa|united states|canada|uk|united kingdom|australia|"
    r"new zealand|europe|emea|apac|north america)\b|"
    r"(?:residents?|citizens?|applicants?|candidates?)\s+(?:of|from|in)\s+"
    r"(?:the\s+)?(?:us|usa|united states|canada|uk|united kingdom|australia|"
    r"new zealand|europe|emea|apac|north america)\s+only"
    r")\b",
    re.I,
)
_WORLDWIDE = re.compile(
    r"\b(?:worldwide|anywhere in the world|open globally|global applicants|"
    r"globally eligible|work from anywhere|any location worldwide)\b",
    re.I,
)
_INDIA = re.compile(
    r"\b(?:india[- ]based|based in india|located in india|remote in india|"
    r"applicants? in india|candidates? in india|residents? of india|"
    r"eligible in india|apply from india|open to india)\b",
    re.I,
)
_REGIONS = re.compile(
    r"\b(?:apac|emea|europe|north america|south america|latin america|"
    r"united states|usa|u\.s\.|canada|united kingdom|uk|australia|new zealand)\b",
    re.I,
)


def classify_eligibility(location="", description="", work_mode=None):
    """Return a cautious category, requiring explicit evidence for eligibility."""
    location = str(location or "").strip()
    description = str(description or "")
    evidence = f"{location}\n{description}"

    restricted = _RESTRICTED.search(evidence)
    if restricted:
        return REGION_RESTRICTED, restricted.group(0)

    if re.search(r"\bindia\b", location, re.I) or _INDIA.search(description):
        return INDIA_ELIGIBLE, location or _INDIA.search(description).group(0)

    worldwide = _WORLDWIDE.search(evidence)
    if worldwide and str(work_mode or "").lower() == "remote":
        return WORLDWIDE_REMOTE, worldwide.group(0)
    if re.fullmatch(r"\s*(?:anywhere|worldwide|global)\s*", location, re.I) and (
        str(work_mode or "").lower() == "remote"
    ):
        return WORLDWIDE_REMOTE, location.strip()

    region = _REGIONS.search(location)
    if region:
        return REGION_RESTRICTED, region.group(0)
    return ELIGIBILITY_UNCLEAR, ""
