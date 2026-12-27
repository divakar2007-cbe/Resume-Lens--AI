import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .parser import extract_skills
from .textsim import tfidf_cosine

JOBS=[
{"Job Role":"AIML Engineer – Artificial Intelligence and Machine Learning","Required Skills":"python, machine learning, deep learning, numpy, pandas, scikit-learn, pytorch, tensorflow, neural networks, model evaluation","Skills":["python","machine learning","deep learning","numpy","pandas","scikit-learn","pytorch","tensorflow","neural networks","model evaluation"]},
{"Job Role":"Machine Learning Engineer","Required Skills":"python, machine learning, pandas, numpy, scikit-learn","Skills":["python","machine learning","pandas","numpy","scikit-learn"]},
{"Job Role":"Data Scientist","Required Skills":"python, machine learning, pandas, numpy, statistics, scikit-learn, sql","Skills":["python","machine learning","pandas","numpy","statistics","scikit-learn","sql"]},
{"Job Role":"Data Analyst","Required Skills":"python, sql, pandas, excel, data analysis","Skills":["python","sql","pandas","excel","data analysis"]},
{"Job Role":"Python Developer","Required Skills":"python, git, sql, rest api","Skills":["python","git","sql","rest api"]},
{"Job Role":"Full Stack Developer","Required Skills":"html, css, javascript, react, sql","Skills":["html","css","javascript","react","sql"]},
{"Job Role":"Cybersecurity Analyst","Required Skills":"linux, python, cybersecurity, git","Skills":["linux","python","cybersecurity","git"]},
{"Job Role":"Backend Developer","Required Skills":"python, fastapi, docker, sql, rest api","Skills":["python","fastapi","docker","sql","rest api"]},
{"Job Role":"Cloud Engineer","Required Skills":"aws, docker, linux, python, rest api","Skills":["aws","docker","linux","python","rest api"]},
]
def recommend_jobs(skills):
    s=set(skills); rows=[]
    for j in JOBS:
        score=round(len(s&set(j["Skills"]))/len(j["Skills"])*100)
        rows.append({"Job Role":j["Job Role"],"Match":score,"Required Skills":j["Required Skills"]})
    return sorted(rows,key=lambda x:x["Match"],reverse=True)


def _plain_text(value):
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_live_jobs(role="", location="", employment_type="", limit=50, timeout=None):
    """Fetch genuine vacancies from a public job source.

    Remotive requires no API key and is used as the default provider. Results
    are normalized and retain the original application URL and source.
    """
    role = (role or "").strip()
    location = (location or "").strip()
    employment_type = (employment_type or "").strip().lower()
    base_url = (os.getenv("RESUME_ANALYZER_JOBS_API_URL") or "https://remotive.com/api/remote-jobs").strip()
    params = {}
    if limit is not None:
        params["limit"] = str(max(1, min(int(limit), 100)))
    if role:
        params["search"] = role
    url = base_url + ("&" if "?" in base_url else "?") + urllib.parse.urlencode(params)
    try:
        timeout = timeout or max(1, int(os.getenv("RESUME_ANALYZER_JOBS_TIMEOUT", "15")))
    except (TypeError, ValueError):
        timeout = 15

    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "ResumeLens/2.0"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError,
            UnicodeDecodeError, OSError) as exc:
        return {"ok": False, "source": "Remotive", "jobs": [], "error": f"Live job source unavailable: {type(exc).__name__}",
                "fetched_at": int(time.time()), "live": True}

    data = payload.get("jobs") if isinstance(payload, dict) and isinstance(payload.get("jobs"), list) else payload.get("data")
    if not isinstance(data, list):
        return {"ok": False, "source": "Remotive", "jobs": [], "error": "Live job source returned an invalid response.",
                "fetched_at": int(time.time()), "live": True}

    jobs = []
    for item in data:
        if not isinstance(item, dict):
            continue
        title = _plain_text(item.get("title") or item.get("name"))
        url_value = str(item.get("url") or item.get("application_url") or "").strip()
        if not title or not url_value:
            continue
        description = _plain_text(item.get("description") or item.get("summary"))
        tags = item.get("tags") or item.get("job_types") or []
        if isinstance(tags, str):
            tags = [tags]
        employment = str(item.get("job_type") or item.get("employment_type") or
                         ("remote" if item.get("remote") else "") or "").strip()
        location_value = _plain_text(item.get("candidate_required_location") or item.get("location") or "Remote")
        posting_date = item.get("publication_date") or item.get("created_at")
        jobs.append({
            "title": title,
            "company": _plain_text(item.get("company_name") or item.get("company")),
            "location": location_value,
            "employment_type": employment or ("Remote" if item.get("remote") else ""),
            "experience": "Experience requirements are listed in the description",
            "description": description,
            "required_skills": [str(tag).strip() for tag in tags if str(tag).strip()],
            "application_url": url_value,
            "source": "Remotive",
            "posting_date": str(posting_date) if posting_date is not None else "",
        })

    if location:
        needle = location.lower()
        jobs = [job for job in jobs if needle in job["location"].lower() or job["location"].lower() in needle
                or "remote" in job["location"].lower()]
    if employment_type:
        jobs = [job for job in jobs if employment_type in job["employment_type"].lower()
                or (employment_type in {"remote", "fully remote"} and "remote" in job["location"].lower())]
    return {"ok": True, "source": "Remotive", "jobs": jobs, "error": "",
            "fetched_at": int(time.time()), "live": True}


def _experience_requirement(text):
    match = re.search(r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)", text.lower())
    if match:
        return float(match.group(1))
    match = re.search(r"(?:minimum|at least)\s+(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", text.lower())
    return float(match.group(1)) if match else None


def match_live_job(resume, job):
    """Score a genuine listing against only the supplied resume."""
    candidate_skills = {str(skill).strip().lower() for skill in resume.get("skills", []) if str(skill).strip()}
    description = str(job.get("description") or "")
    required = {str(skill).strip().lower() for skill in job.get("required_skills", []) if str(skill).strip()}
    detected = {str(skill).lower() for skill in extract_skills(description)}
    required |= detected
    if not required:
        title_words = set(re.findall(r"[a-z][a-z0-9+#.-]{2,}", str(job.get("title") or "").lower()))
        required |= {word for word in title_words if word not in {"senior", "junior", "lead", "engineer", "developer"}}

    matched = sorted(required & candidate_skills)
    missing = sorted(required - candidate_skills)
    if required:
        skill_score = len(matched) / len(required) * 100
    else:
        skill_score = 0

    text_score = 0
    if resume.get("text") and description:
        try:
            text_score = float(tfidf_cosine(resume["text"], [description])[0]) * 100
        except Exception:
            text_score = 0
    score = round(min(100, skill_score * 0.7 + text_score * 0.3))

    resume_years = float(resume.get("experience_years") or 0)
    required_years = _experience_requirement(description)
    experience_status = "Not specified"
    if required_years is not None:
        experience_status = "Meets" if resume_years >= required_years else f"Needs {required_years:g} years (resume: {resume_years:g})"

    reason = []
    if matched:
        reason.append("Matched candidate skills: " + ", ".join(matched[:8]))
    else:
        reason.append("No listed required skills were detected in this resume.")
    if missing:
        reason.append("Missing or weakly demonstrated requirements: " + ", ".join(missing[:8]))
    reason.append(f"Experience requirement: {experience_status}.")
    return {
        "match_score": score,
        "matched_skills": matched,
        "missing_skills": missing,
        "required_skills": sorted(required),
        "experience_requirement": required_years,
        "experience_status": experience_status,
        "reason": " ".join(reason),
    }
