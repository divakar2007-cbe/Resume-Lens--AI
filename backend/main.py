from __future__ import annotations

import io
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from services.analyzer import analyze_resume, build_resume_improvements
from services.builder import from_parsed, to_docx, to_pdf
from services.chat import ResumeChat
from services.database import clear_history, delete_record, get_history, get_stats, save_analysis
from services.interview import evaluate_answer, generate_questions, summarize_session
from services.parser import ResumeParsingError, parse_resume
from services.recommender import fetch_live_jobs, match_live_job
from services.roadmap import build_learning_roadmap


app = FastAPI(title="ResumeLens API", version="2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_RESUMES: dict[str, dict] = {}
_ANALYSES: dict[str, dict] = {}


class UploadedResume(io.BytesIO):
    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name


class ChatRequest(BaseModel):
    resume_id: str
    question: str = Field(min_length=1, max_length=2000)


class InterviewRequest(BaseModel):
    resume_id: str
    role: str = "General / Fresher"
    categories: list[str] = Field(default_factory=lambda: ["Technical", "HR", "Project", "Experience"])
    per_category: int = Field(default=2, ge=1, le=5)


class AnswerRequest(BaseModel):
    question: dict
    answer: str = Field(max_length=10000)


class BuilderRequest(BaseModel):
    document: dict
    template: str = "Classic"


def _upload_to_resume(upload: UploadFile) -> tuple[str, dict]:
    data = upload.file.read()
    wrapped = UploadedResume(data, upload.filename or "resume")
    parsed = parse_resume(wrapped)
    rid = str(uuid4())
    _RESUMES[rid] = parsed
    return rid, parsed


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ResumeLens API"}


@app.post("/api/analyze")
async def analyze(
    file: UploadFile = File(...),
    job_description: str = Form(default=""),
    use_semantic: bool = Form(default=False),
):
    try:
        data = await file.read()
        rid = str(uuid4())
        parsed = parse_resume(UploadedResume(data, file.filename or "resume"))
    except ResumeParsingError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    _RESUMES[rid] = parsed
    result = analyze_resume(parsed, job_description, use_semantic=use_semantic)
    result["resume_id"] = rid
    result["resume"] = parsed
    result["improvements"] = [
        {"original": original, "suggestion": suggestion}
        for original, suggestion in build_resume_improvements(parsed["text"], parsed.get("sections"))
    ]
    _ANALYSES[rid] = result
    try:
        save_analysis(parsed, result)
    except Exception:
        pass
    return result


@app.post("/api/chat")
def chat(request: ChatRequest):
    resume = _RESUMES.get(request.resume_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume analysis session not found")
    analysis = _ANALYSES.get(request.resume_id)
    return ResumeChat(resume, analysis).answer(request.question)


@app.post("/api/interview/questions")
def interview_questions(request: InterviewRequest):
    resume = _RESUMES.get(request.resume_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume analysis session not found")
    return {"questions": generate_questions(
        resume, role=request.role, categories=request.categories, per_category=request.per_category
    ), "limitations": "Questions and scores are heuristic practice feedback, not real interviewer judgments."}


@app.post("/api/interview/evaluate")
def interview_evaluate(request: AnswerRequest):
    return evaluate_answer(request.question, request.answer)


@app.post("/api/interview/summary")
def interview_summary(evaluations: list[dict]):
    return summarize_session(evaluations)


@app.get("/api/jobs/{resume_id}")
def jobs(resume_id: str):
    resume = _RESUMES.get(resume_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume analysis session not found")
    fetched = fetch_live_jobs(limit=50)
    listings = []
    if fetched["ok"]:
        listings = [dict(job, **match_live_job(resume, job)) for job in fetched["jobs"]]
    return {
        "profiles": [],
        "source": fetched["source"],
        "live_listings": listings,
        "notice": fetched["error"] or "Genuine live listings; original application URLs are provided.",
        "fetched_at": fetched["fetched_at"],
    }


@app.get("/api/roadmap/{resume_id}")
def roadmap(resume_id: str):
    analysis = _ANALYSES.get(resume_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Resume analysis session not found")
    return build_learning_roadmap(analysis.get("skill_gap_priority", []))


@app.get("/api/history")
def history():
    return {"items": get_history(), "stats": get_stats()}


@app.delete("/api/history")
def clear_all_history():
    return {"deleted": clear_history()}


@app.delete("/api/history/{record_id}")
def remove_history(record_id: int):
    return {"deleted": delete_record(record_id)}


@app.post("/api/builder/from-resume/{resume_id}")
def builder_from_resume(resume_id: str):
    resume = _RESUMES.get(resume_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume analysis session not found")
    return from_parsed(resume)


@app.post("/api/builder/preview")
def builder_preview(request: BuilderRequest):
    from services.builder import to_html
    return {"html": to_html(request.document, request.template)}


@app.post("/api/builder/export/docx")
def builder_docx(request: BuilderRequest):
    content = to_docx(request.document, request.template)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": 'attachment; filename="ResumeLens.docx"'})


@app.post("/api/builder/export/pdf")
def builder_pdf(request: BuilderRequest):
    content = to_pdf(request.document, request.template)
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="ResumeLens.pdf"'})


@app.post("/api/recruiter/rank")
async def recruiter_rank(files: list[UploadFile] = File(...), job_description: str = Form(...)):
    if len(files) > 20:
        raise HTTPException(status_code=422, detail="A maximum of 20 resumes can be compared")
    rows = []
    for upload in files:
        try:
            parsed = parse_resume(UploadedResume(await upload.read(), upload.filename or "resume"))
        except ResumeParsingError as exc:
            rows.append({"candidate": upload.filename or "Unknown", "error": str(exc), "match_score": None})
            continue
        result = analyze_resume(parsed, job_description)
        rows.append({
            "candidate": parsed.get("name") or upload.filename or "Unknown",
            "filename": upload.filename,
            "match_score": result["match_score"],
            "ats_score": result["ats_score"],
            "skill_match": result["skill_match"],
            "matched_skills": result["matched_skills"],
            "missing_skills": result["missing_skills"],
            "job_fit_breakdown": result["job_fit_breakdown"],
        })
    rows.sort(key=lambda r: (r.get("match_score") is not None, r.get("match_score") or -1), reverse=True)
    return {"job_description": job_description, "candidates": rows}


DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=DIST_DIR, html=True), name="frontend")
