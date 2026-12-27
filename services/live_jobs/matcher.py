"""Transparent heuristic job-to-resume matching with explicit confidence."""
import re

from services.jd_analyzer import analyze_job_description
from services.parser import extract_skills
from .eligibility import (
    ELIGIBILITY_UNCLEAR,
    INDIA_ELIGIBLE,
    REGION_RESTRICTED,
    WORLDWIDE_REMOTE,
)
from .location import location_match_type

_GENERIC_ROLE_WORDS = {
    "and", "for", "with", "the", "job", "role", "position", "engineer",
    "developer", "analyst", "scientist", "specialist", "senior", "junior",
    "entry", "level", "fresher", "intern", "internship", "full", "time",
}
_YEARS_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience", re.I
)
_TOKEN_RE = re.compile(r"[a-z0-9+#.]+", re.I)
_WEIGHTS = {"skills": 0.60, "role": 0.20, "experience": 0.10, "tools": 0.10}
_TARGET_WEIGHTS = {
    "candidate_skills": 0.30,
    "title_relevance": 0.30,
    "responsibilities": 0.20,
    "education": 0.05,
    "experience": 0.05,
    "eligibility": 0.10,
}
_DOMAIN_STOPWORDS = {
    "about", "able", "across", "applicants", "application", "applications", "business",
    "candidate", "candidates", "company", "create", "development", "environment",
    "equal", "experience", "including", "individual", "individuals", "looking", "new",
    "opportunity", "opportunities", "position", "responsibilities", "responsibility",
    "role", "team", "teams", "using", "work", "working", "year", "years",
}


def _skills(values):
    found = set()
    for value in values:
        text = str(value or "").strip().lower()
        if not text:
            continue
        extracted = extract_skills(text)
        found.update(extracted or [text])
    return found


def _role_terms(text):
    return {
        token.lower()
        for token in _TOKEN_RE.findall(text or "")
        if len(token) > 2 and token.lower() not in _GENERIC_ROLE_WORDS
    }


def _explicit_years(text):
    values = [float(value) for value in _YEARS_RE.findall(text or "")]
    return max(values) if values else None


def _title_features(text):
    text = (text or "").lower().replace("&", " and ")
    features = set()
    if re.search(r"\b(?:artificial intelligence|ai)\b", text):
        features.add("artificial intelligence")
    if re.search(r"\b(?:machine learning|ml)\b", text):
        features.add("machine learning")
    if re.search(r"\bdeep learning\b", text):
        features.add("deep learning")
    if re.search(r"\b(?:natural language processing|nlp)\b", text):
        features.add("nlp")
    if re.search(r"\bdata scientist\b|\bdata science\b", text):
        features.add("data science")
    if re.search(r"\bdata engineer\b", text):
        features.add("data engineering")
    if re.search(r"\bdata analyst\b", text):
        features.add("data analysis")
    if re.search(r"\b(?:software developer|software engineer)\b", text):
        features.add("software development")
    generic = _GENERIC_ROLE_WORDS | {
        "ai", "ml", "nlp", "data", "software", "machine", "artificial", "science",
        "natural", "language", "deep", "engineering", "intern", "internship",
    }
    features.update(
        token.lower()
        for token in _TOKEN_RE.findall(text)
        if len(token) > 2 and token.lower() not in generic
    )
    return features


def _domain_terms(info):
    return {
        str(term).lower()
        for term in info.get("domain_keywords", [])
        if str(term).lower() not in _DOMAIN_STOPWORDS
    }


def _candidate_education_fit(resume, listing_info):
    required = listing_info.get("education_requirements") or []
    if not required:
        return None
    education = " ".join((str(resume.get("education") or ""), str(resume.get("text") or ""))).lower()
    if not education.strip():
        return None
    has_bachelor = bool(re.search(r"\b(?:b\.?\s?tech|b\.?\s?sc|bachelor|bca|b\.?\s?e)\b", education))
    has_master = bool(re.search(r"\b(?:m\.?\s?tech|m\.?\s?sc|master|mca|m\.?\s?e)\b", education))
    has_doctorate = bool(re.search(r"\b(?:ph\.?d|doctorate)\b", education))
    fits = []
    for requirement in required:
        level = requirement.lower()
        if "doctor" in level or "phd" in level:
            fits.append(has_doctorate)
        elif "master" in level:
            fits.append(has_master or has_doctorate)
        elif "bachelor" in level:
            fits.append(has_bachelor or has_master or has_doctorate)
        else:
            fits.append(requirement.lower() in education)
    return round(sum(fits) / len(fits) * 100)


def _candidate_experience_fit(resume, listing_info, listing_text):
    required_years = listing_info.get("min_experience_years")
    resume_years = resume.get("experience_years")
    if required_years is not None and isinstance(resume_years, (int, float)):
        if required_years <= 0:
            return 100
        return round(min(100, max(0, resume_years / required_years * 100)))

    entry_level = bool(re.search(
        r"\b(?:intern(?:ship)?|fresher|entry[- ]level|new[- ]grad(?:uate)?|students?)\b",
        listing_text,
        re.I,
    ))
    senior = bool(re.search(r"\b(?:senior|lead|principal|staff engineer)\b", listing_text, re.I))
    if entry_level:
        return 100
    if senior and isinstance(resume_years, (int, float)) and resume_years < 2:
        return 0
    return None


def _target_job_match(resume, job, target_job_description, preferred_location):
    resume = resume or {}
    job = job or {}
    title = str(job.get("title") or "")
    description = str(job.get("description") or "")
    listing_info = analyze_job_description(title + "\n" + description)
    target_info = analyze_job_description(target_job_description)

    explicit_required = _skills(job.get("required_skills") or [])
    required = explicit_required | set(listing_info.get("required_skills", []))
    preferred = set(listing_info.get("preferred_skills", [])) - required
    project_values = resume.get("projects") or []
    project_text = " ".join(
        " ".join(str(value) for value in project.values())
        if isinstance(project, dict) else str(project)
        for project in project_values
    )
    candidate_skills = _skills(list(resume.get("skills") or []) + [project_text])
    matched_required = sorted(required & candidate_skills)
    missing_required = sorted(required - candidate_skills)
    matched_preferred = sorted(preferred & candidate_skills)
    missing_preferred = sorted(preferred - candidate_skills)

    listing_skill_score = None
    if required:
        listing_skill_score = len(matched_required) / len(required) * 100
        if preferred:
            listing_skill_score = listing_skill_score * 0.8 + (
                len(matched_preferred) / len(preferred) * 100 * 0.2
            )
    elif preferred:
        listing_skill_score = len(matched_preferred) / len(preferred) * 100

    target_title = target_info.get("job_title") or ""
    target_title_features = _title_features(target_title)
    listing_title_features = _title_features(title)
    title_relevance = None
    if target_title_features:
        title_relevance = round(
            len(target_title_features & listing_title_features) / len(target_title_features) * 100
        )

    target_skills = set(target_info.get("required_skills", []))
    target_preferred = set(target_info.get("preferred_skills", [])) - target_skills
    target_required_match = sorted(target_skills & candidate_skills)
    target_required_missing = sorted(target_skills - candidate_skills)
    target_preferred_match = sorted(target_preferred & candidate_skills)
    target_preferred_missing = sorted(target_preferred - candidate_skills)
    target_skill_score = None
    if target_skills:
        target_skill_score = len(target_required_match) / len(target_skills) * 100
        if target_preferred:
            target_skill_score = target_skill_score * 0.8 + (
                len(target_preferred_match) / len(target_preferred) * 100 * 0.2
            )
    elif target_preferred:
        target_skill_score = len(target_preferred_match) / len(target_preferred) * 100
    if listing_skill_score is not None and target_skill_score is not None:
        candidate_skill_score = listing_skill_score * 0.65 + target_skill_score * 0.35
    else:
        candidate_skill_score = listing_skill_score if listing_skill_score is not None else target_skill_score

    listing_skills = required | preferred
    responsibility_signals = []
    target_skill_set = target_skills | target_preferred
    if target_skill_set:
        responsibility_signals.append(
            len(target_skill_set & listing_skills) / len(target_skill_set) * 100
        )
    target_domains = _domain_terms(target_info)
    listing_domains = _domain_terms(listing_info)
    if target_domains:
        responsibility_signals.append(
            len(target_domains & listing_domains) / len(target_domains) * 100
        )
    responsibilities = (
        round(sum(responsibility_signals) / len(responsibility_signals))
        if responsibility_signals else None
    )

    listing_text = title + "\n" + description
    education_info = dict(listing_info)
    if not education_info.get("education_requirements"):
        education_info["education_requirements"] = target_info.get("education_requirements", [])
    experience_info = dict(listing_info)
    if experience_info.get("min_experience_years") is None:
        experience_info["min_experience_years"] = target_info.get("min_experience_years")
    education_fit = _candidate_education_fit(resume, education_info)
    experience_fit = _candidate_experience_fit(resume, experience_info, listing_text)
    eligibility = job.get("eligibility_status", ELIGIBILITY_UNCLEAR)
    if job.get("location_match"):
        eligibility_fit = 100
    elif preferred_location:
        eligibility_fit = 100 if location_match_type(
            job, country=preferred_location, include_worldwide_remote=True
        ) else (0 if eligibility == REGION_RESTRICTED else 35)
    else:
        eligibility_fit = {
            INDIA_ELIGIBLE: 100,
            WORLDWIDE_REMOTE: 100,
            ELIGIBILITY_UNCLEAR: 50,
            REGION_RESTRICTED: 25,
        }.get(eligibility, 50)

    measures = {
        "candidate_skills": candidate_skill_score,
        "title_relevance": title_relevance,
        "responsibilities": responsibilities,
        "education": education_fit,
        "experience": experience_fit,
        "eligibility": eligibility_fit,
    }
    available_weight = sum(_TARGET_WEIGHTS[name] for name, value in measures.items() if value is not None)
    score = None
    if available_weight:
        score = round(
            sum(_TARGET_WEIGHTS[name] * value for name, value in measures.items() if value is not None)
            / available_weight
        )
    if (score is not None and title_relevance is not None and title_relevance < 15
            and responsibilities is not None and responsibilities < 25):
        score = min(score, 40)

    if score is not None and available_weight < 0.55:
        score = None
    if score is None:
        confidence = "Low"
    elif available_weight < 0.85:
        confidence = "Medium"
    else:
        confidence = "High"

    details = [
        f"Target-title relevance: {title_relevance if title_relevance is not None else 'not available'}%.",
        f"Responsibilities and target skills: {responsibilities if responsibilities is not None else 'not available'}%.",
        f"Candidate required-skill coverage: {round(candidate_skill_score) if candidate_skill_score is not None else 'not available'}%.",
        f"Applicant eligibility: {job.get('eligibility_label', 'Eligibility unclear – verify with employer')}.",
    ]
    if job.get("location_match"):
        details.append(f"Location result: {job['location_match']}.")
    if missing_required:
        details.append("Required skill gaps: " + ", ".join(missing_required) + ".")
    if missing_preferred:
        details.append("Preferred skill gaps: " + ", ".join(missing_preferred) + ".")
    if target_required_missing:
        details.append("Active Job Description skill gaps: " + ", ".join(target_required_missing) + ".")
    if target_preferred_missing:
        details.append("Active Job Description preferred gaps: " + ", ".join(target_preferred_missing) + ".")
    if education_fit is not None:
        details.append(f"Education compatibility: {education_fit}%.")
    if experience_fit is not None:
        details.append(f"Experience and entry-level compatibility: {experience_fit}%.")
    details.append("This is an estimated compatibility signal, not a hiring probability.")

    return {
        "match_score": score,
        "match_confidence": confidence,
        "matched_skills": sorted(
            set(matched_required) | set(matched_preferred)
            | set(target_required_match) | set(target_preferred_match)
        ),
        "missing_skills": sorted(
            set(missing_required) | set(missing_preferred)
            | set(target_required_missing) | set(target_preferred_missing)
        ),
        "matched_required_skills": sorted(set(matched_required) | set(target_required_match)),
        "missing_required_skills": sorted(set(missing_required) | set(target_required_missing)),
        "matched_preferred_skills": sorted(set(matched_preferred) | set(target_preferred_match)),
        "missing_preferred_skills": sorted(set(missing_preferred) | set(target_preferred_missing)),
        "required_skills": sorted(required | target_skills),
        "preferred_skills": sorted(preferred | target_preferred),
        "title_relevance": title_relevance,
        "responsibility_relevance": responsibilities,
        "education_compatibility": education_fit,
        "experience_compatibility": experience_fit,
        "match_reason": " ".join(details),
    }


def match_job(resume, job, target_job_description="", preferred_location=""):
    if target_job_description and target_job_description.strip():
        return _target_job_match(resume, job, target_job_description, preferred_location)

    resume = resume or {}
    job = job or {}
    resume_text = str(resume.get("text") or "")
    description = str(job.get("description") or "")

    explicit_required = _skills(job.get("required_skills") or [])
    description_required = _skills(extract_skills(description))
    required = explicit_required | description_required
    candidate_skills = _skills(resume.get("skills") or [])
    matched = sorted(required & candidate_skills)
    missing = sorted(required - candidate_skills)

    scores = {}
    if required:
        scores["skills"] = len(matched) / len(required) * 100

    title = str(job.get("title") or "")
    title_terms = _role_terms(title)
    resume_terms = _role_terms(resume_text)
    if title_terms and resume_terms:
        scores["role"] = len(title_terms & resume_terms) / len(title_terms) * 100

    required_years = _explicit_years(description)
    resume_years = _explicit_years(resume_text)
    if required_years is not None and resume_years is not None:
        scores["experience"] = 100 if resume_years >= required_years else 0

    tagged_skills = set()
    for tag in job.get("tags") or []:
        tagged_skills.update(extract_skills(str(tag)))
    if tagged_skills:
        scores["tools"] = len(tagged_skills & candidate_skills) / len(tagged_skills) * 100

    available_weight = sum(_WEIGHTS[name] for name in scores)
    score = None
    if available_weight:
        score = round(sum(scores[name] * _WEIGHTS[name] for name in scores) / available_weight)

    sufficiently_detailed = len(description.strip()) >= 120 and bool(required)
    if score == 100 and available_weight < 1:
        score = 99
    if score is not None and not sufficiently_detailed:
        score = min(score, 79)

    if score is None or available_weight < 0.5 or not sufficiently_detailed:
        confidence = "Low"
    elif available_weight < 0.9:
        confidence = "Medium"
    else:
        confidence = "High"

    details = []
    if required:
        details.append(f"Matched {len(matched)} of {len(required)} extracted or listed skills.")
    else:
        details.append("The posting does not provide enough skill detail for a skills comparison.")
    if "role" in scores:
        details.append("Role relevance uses literal title-term overlap with resume text.")
    if "experience" in scores:
        details.append(
            "Explicit experience years: "
            f"{resume_years:g} in the resume versus {required_years:g} in the posting."
        )
    else:
        details.append("Experience compatibility was not scored because explicit years were unavailable.")
    if not sufficiently_detailed:
        details.append("Limited posting detail lowers confidence and caps the estimate.")
    elif available_weight < 1:
        details.append("Unavailable evidence dimensions prevent a complete compatibility score.")
    details.append("This is an estimated compatibility signal, not a hiring probability.")

    return {
        "match_score": score,
        "match_confidence": confidence,
        "matched_skills": matched,
        "missing_skills": missing,
        "required_skills": sorted(required),
        "match_reason": " ".join(details),
    }
