# 🤖 AI-Powered Resume Analyzer & Job Recommendation System

A portfolio-ready AI/NLP resume intelligence app that analyzes resumes,
compares them with job descriptions, calculates an explainable job-fit score,
detects and prioritizes skill gaps, performs ATS-style checks, answers
questions about a resume, builds and exports resumes, plans learning, runs
mock interviews, and ranks multiple candidates for recruiters.

Core resume processing uses free, open-source libraries and runs locally; no
generative model is required. Live job search is an optional server-side
integration with public listing providers.
Where a feature could be mistaken for something stronger than it is (the ATS
score, job recommendations, interview feedback), the app and this README say
what it actually is.

## App pages

The interface is a dark, minimal design system ("ResumeLens"): deep-navy surfaces, one indigo-violet accent,
animated score rings and charts drawn as inline SVG, and a grouped sidebar. It
uses no external fonts or scripts, honours "reduce motion", and is a single
theme (there is no light-theme toggle). The Live Jobs page makes server-side
requests to its configured job-listing providers only when a search is submitted.

| Page | What it does |
|---|---|
| Home | Hero, the Talk-to-Resume entry point, live statistics from saved analyses, and recent activity; feature navigation stays in the sidebar |
| Analyze Resume | Upload workspace with step-by-step progress; results in five tabs: Overview, Skills, Score explanation, Improvements, Job fit & export |
| Talk to Resume | Full-width conversation with suggested questions, resume evidence, and an expandable job-description fit check |
| Dashboard | Averages from valid saved scores, current/latest resume details and ATS radar, skill insights, timestamped score trends, and a read-only Plan Your Learning section |
| Resume Builder | Editor with a **live formatted preview**, Classic / Modern templates, DOCX and PDF export, optional reordering of existing skills |
| Job Recommendation | Existing resume-based role recommendations and comparison with the Job Description entered in Resume Analyzer |
| Live Job Recommendation | Separate worldwide location and keyword search, with live listings scored against the active resume and Job Description |
| Skill Roadmap | Coverage ring, phased timeline, priority filter, per-skill learning plan with official documentation links |
| Mock Interview | One question at a time with previous/next, criteria-based feedback per answer, and a session summary |
| Recruiter Workspace | Explainable ranking (bars, not just numbers), using the active Job Description, with search, minimum-score filter, sorting, CSV export and candidate details |
| Compare Versions | Two to four versions against a baseline and the active Job Description, with metric deltas and a plain-language list of what changed |
| Model Evaluation | Demo-classifier metrics, confusion matrix, metric explanations, and an environment check |
| History | Activity timeline, search, open a record, delete one record or all |

**Architecture.** ResumeLens retains the previous premium Streamlit interface and reuses the existing `services/`
resume-analysis layer for parsing, scoring, job matching, the assistant, builder, roadmap, interview and recruiter
workflows. FastAPI/React files from the enhanced working copy remain optional reference code and are not the
primary application. The optional FastAPI service in `backend/main.py` does not implement authentication or
resume-owner checks. Do not expose or run it as a public service until those protections are implemented; deploy
the Streamlit `app.py` entry point only.

## Run locally

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open `http://127.0.0.1:8501` after Streamlit reports that it is running.

## Streamlit Community Cloud

- Select repository `divakar2007-cbe/Resume-Lens--AI`, branch `main`, and main file path `app.py`.
- Select Python 3.12 to match the tested local and Docker runtime.
- Add this root-level value under App settings > Secrets:

  ```toml
  RESUME_ANALYZER_REQUIRE_LOGIN = "1"
  ```

  The app reads this setting from the environment; Streamlit exposes root-level secrets as environment variables.
  No API credentials are required for core resume analysis or live job search.
  Jobicy and Remotive are public sources. Do not set the login requirement to
  `0` on a public deployment.
- The root `requirements.txt` supplies the Streamlit dependencies, and `.streamlit/config.toml` sets the 10 MB upload
  limit. No separate API service is needed.
- SQLite is stored at `database/resume_analyzer.db` by default. `RESUME_ANALYZER_DB_DIR` changes only its local
  filesystem directory; it does not configure a remote database. Community Cloud local storage is ephemeral, so
  accounts and history may be lost after restarts or redeployments. Durable persistence requires a managed database
  and a database adapter/configuration that this project does not currently provide.

## Features

### Candidate mode
- PDF/DOCX/TXT resume upload, with graceful error handling for empty,
  corrupted, encrypted, unsupported, or scanned/image-only files
- Structured resume extraction: contact info (email, phone, LinkedIn,
  GitHub), education, experience, skills, projects, certifications,
  achievements
- Resume section detection (Summary, Objective, Education, Experience,
  Projects, Skills, Certifications, Achievements, Publications, Contact)
- Technical skill extraction with alias normalization (e.g. "scikit-learn" /
  "scikit learn" / "sklearn" all recognize as one skill) and categorization
  (Programming Languages, Web Development, Databases, Cloud, DevOps,
  Machine Learning, Artificial Intelligence, Data Science, Tools,
  Cybersecurity, Soft Skills)
- Job description analysis with matched and missing skills
- TF-IDF similarity, with optional Sentence Transformer semantic similarity
- Explainable Job Match Score
- Explainable ATS Compatibility Score with a five-factor breakdown (see
  below)
- Resume strengths and weaknesses, generated from what was actually
  detected in the resume (not generic praise)
- Recommended job roles
- Job recommendation table
- Personalized improvement suggestions
- Weak bullet-point detection with guidance on how to strengthen each one —
  never fabricates technologies, numbers, or outcomes not already present
  in the resume
- Job description intelligence: rule-based extraction of job title,
  required vs. preferred skills, education/experience requirements, tools,
  and domain keywords — undetected fields show as empty/unknown, never
  guessed
- Enhanced Job Fit Breakdown: a supplementary diagnostic layer (Technical
  Skill Alignment, Keyword Alignment, Semantic Relevance, Education
  Alignment, Experience Alignment) — additive only, never replaces the
  primary Job Match score
- Prioritized skill gaps: each missing skill labeled High/Medium/Low
  priority with a reason, a genuine quote from the job description as
  evidence, and a suggested action that never tells the candidate to
  fabricate experience
- JSON report download

### Resume Version Comparison (optional)
- Compare an original vs. a revised resume against the same job description
- Side-by-side diff of ATS score, Job Match, Skill Match, Keyword Coverage,
  Semantic Relevance, skill gaps, and detected sections
- Fully optional — does not alter the single-resume analysis workflow

### Recruiter mode
- Upload multiple resumes
- Compare every resume with one job description
- Rank candidates automatically
- Show match score, ATS score, matched skills and gaps, plus diagnostic
  Keyword/Experience/Education alignment columns
- Highlight top candidate, with an explanation of its remaining
  high-priority skill gaps

### ML evaluation
- Labeled demonstration dataset
- TF-IDF + Logistic Regression pipeline
- Train/test split
- Accuracy, precision, recall and F1
- Confusion matrix

## ATS Compatibility Score — methodology

The ATS Compatibility Score is an **application-defined heuristic score**,
not an official score from any ATS vendor and not a guarantee of how a
specific real-world ATS product will parse a given file. It is a rule-based
average of five factors, each 0-100:

| Factor | What it measures |
|---|---|
| Contact Information | Email present, phone present, LinkedIn/GitHub link present (each counts equally) |
| Section Completeness | Whether a Summary/Objective, Education, Experience, Skills, and Projects section were detected |
| Skills Coverage | Overlap between the resume's detected skills and the target job description's skills (or a breadth check when no JD is supplied) |
| Keyword Coverage | Raw token overlap between resume text and the job description |
| Content Quality | Readable length (150-1800 words), presence of action-oriented language, presence of measurable results (%, counts, etc.) |

The overall score is the unweighted average of the five factors. No machine
learning model, and no external "ATS simulation," is involved in this
score — every input is directly inspectable in the resume text, which is
why it's shown alongside a full breakdown rather than a single number.

## Job matching methodology

The **primary Job Match score** is a weighted blend: 55% skill overlap, 30%
similarity (TF-IDF or, optionally, Sentence-Transformer semantic similarity),
15% keyword overlap — then blended 75/25 with the ATS Compatibility Score.
This methodology is unchanged from earlier project phases.

The **Enhanced Job Fit Breakdown** shown alongside it is an additional,
separately-labeled diagnostic layer — Technical Skill Alignment, Keyword
Alignment, and Semantic Relevance reuse the exact same underlying numbers as
the primary score (just presented per-factor), while Education Alignment and
Experience Alignment are simple heuristic text/number comparisons against
whatever the job description analyzer detected. **This breakdown never
overwrites or silently changes the primary Job Match score** — if a factor
can't be determined (e.g. the job description states no experience
requirement), it's shown as "Not specified" rather than guessed.

## Job description extraction methodology

`services/jd_analyzer.py` splits the pasted job description into sentences
and applies rule-based checks:
- **Job title**: the first short line of the text (heuristic — not always
  present or correctly identified).
- **Required vs. preferred skills**: skills detected via the same skill
  taxonomy used for resumes; a skill is bucketed as *preferred* only if its
  sentence contains an explicit marker word ("preferred", "nice to have",
  "a plus", "bonus", "desirable"), otherwise it's treated as *required* (the
  common case: a plain requirements list with no such markers).
- **Education/experience requirements**: regex over common phrasings
  ("Bachelor's degree", "3+ years of experience", etc.).
- **Domain keywords**: the most frequent non-stopword, non-skill words in
  the text — a simple frequency signal, not a topic model.

None of this claims perfect extraction — undetected fields come back empty
or `None`, never invented.

## Skill-gap analysis methodology

For each skill present in the job description but missing from the resume,
the system reports a priority (High if the job description's required-skill
extraction includes it, Medium if only the preferred-skill extraction
includes it, Low otherwise), a plain-language reason, a genuine sentence
quoted from the job description as evidence, and a suggested action. The
suggested action always asks the candidate to add the skill **only if they
genuinely have relevant experience** — it never instructs fabricating a
skill, and evidence text is always a real excerpt from the pasted job
description, never generated.

## Recruiter ranking methodology

Recruiter Ranking runs the exact same `analyze_resume()` pipeline used for
Candidate Analysis, once per uploaded resume, against one shared job
description. The ranking table's primary sort key is the same Job Match
score as Candidate Analysis; the additional Keyword/Experience/Education
Alignment columns are the same diagnostic factors described above, shown
per-candidate so a recruiter can see *why* two similarly-scored candidates
differ.

## Resume version comparison

An optional feature (its own tab) for comparing two resumes — e.g. an
original and a revised draft — against the same job description. It reruns
the standard analysis on each and reports the numeric difference for ATS
Score, Job Match, Skill Match, Keyword Coverage, Semantic Relevance, skill
gap count, and detected section count, plus which specific skills were
resolved or newly missing between the two versions. It does not change or
share state with the single-resume Candidate Analysis workflow.

## Responsible AI & limitations

- The **ATS Compatibility Score** is an application-defined heuristic — not
  an official score from any ATS vendor, and not a guarantee of how a real
  ATS product will parse a given file.
- **Skill, section, and job-description extraction** are heuristic/regex/
  taxonomy-based, not a trained NLP model — unusual formats, non-standard
  headings, or atypical phrasing may be missed or misread.
- **Semantic matching** is embedding cosine similarity, not a judgment of
  genuine candidate-role fit.
- **Education/Experience Alignment** are simple text/number comparisons —
  they do not recognize equivalent degrees or credentials the job
  description didn't literally name.
- These results are intended to **assist** a candidate's self-review or a
  recruiter's initial screening — never to make a final hiring decision on
  their own.
- The system is designed to never invent skills, achievements, numbers,
  experience, or job-description requirements that aren't present in the
  source text; where something can't be reliably detected, it is shown as
  empty/unknown rather than guessed.

## Grounded resume Q&A (Talk to Resume)

`services/chat.py` is retrieval-based, not generative. A question is routed to
a handler that reads structured fields the parser already extracted (skills,
projects, education, contact), to the existing analysis (strengths,
weaknesses, score, skill gaps), or - for open questions - to TF-IDF retrieval
over resume lines, which are quoted verbatim. If nothing relevant is found the
assistant says it couldn't find the answer. It cannot produce an answer that
isn't in the resume or analysis, which also means it is far less flexible than
an LLM-based assistant.

An optional OpenAI-compatible provider can be enabled with environment variables:

```powershell
$env:RESUME_ANALYZER_LLM_PROVIDER="openai-compatible"
$env:RESUME_ANALYZER_LLM_API_KEY="your-key"
$env:RESUME_ANALYZER_LLM_MODEL="your-model"
$env:RESUME_ANALYZER_LLM_BASE_URL="https://your-provider.example/v1"
$env:RESUME_ANALYZER_LLM_TIMEOUT="20"
```

`openai` uses `https://api.openai.com/v1` when no base URL is supplied. Credentials
stay in server environment variables; they are never rendered in the interface.
Missing credentials, provider errors, timeouts and invalid responses automatically
fall back to the evidence-grounded retrieval assistant.

## Evidence-grounded resume suggestions

The Resume Builder includes factual before-and-after suggestion records for
summary, experience/project bullets, technical skills, optional job-description
keywords and resume readability. Suggestions require the candidate to supply
verified details for placeholders and metrics. Users can accept or reject each
record, and only explicitly accepted safe changes are applied to the Builder;
the uploaded resume and saved analysis records are never overwritten.

## Mock interview feedback

Feedback is rule-based and shows exactly which criteria were met. Technical
answers are scored on depth (25), key-concept coverage against a per-question
keyword list (45), reasoning connectors (15) and a concrete example or tool
(15); other answers on depth (25), situation-task-action-result structure
(35), specifics (20) and outcome (20). Keyword matching rewards vocabulary,
not correctness, so a fluent but wrong answer can score well and a correct
answer in unusual wording can score low. Treat it as practice guidance, not a
prediction of a real interviewer's judgment. Feedback never suggests inventing
numbers or results.

## Shared recommendation context

The Job Description is entered once in Resume Analyzer and shared session-
locally with the resume assistant, Resume Builder suggestions, both
recommendation pages, Recruiter Workspace, and Compare Versions. It is not
stored in analysis history or sent to job providers. Live results are hidden
when the active resume, Job Description, or search inputs change until a new
search is submitted.

## Job recommendations

The **Job Recommendation** page keeps the built-in resume-skill role profiles.
The separate **Live Job Recommendation** page accepts country, state/province/
region, city or a complete location, plus an optional keyword. Jobicy is a
remote-jobs source with a country/region taxonomy; its geo filter is not
city-level. Remotive is also a remote-jobs source and has no location query
parameter, so its applicant eligibility is checked locally. Neither source is treated as
worldwide-eligible unless the listing says so. Provider coverage varies by
country; unsupported or unavailable providers are reported rather than
represented as a complete local-job search.

Jobicy pagination is followed until the provider reports no more pages.
Remotive's public API returns its available feed; it is cached for six
hours to respect its request guidance. Duplicate listings are merged while
retaining source links.

Resume-to-listing comparisons are computed locally and are heuristic
compatibility estimates, not hiring probabilities. Providers receive only
search terms and location fields supported by their APIs; resume text, contact
details, match scores, and the full Job Description are not sent. Live listings depend on third-party availability,
rate limits, and each listing's eligibility rules. Listings distinguish
worldwide remote, India-eligible, region-restricted, and unclear eligibility;
remote work mode alone does not imply worldwide eligibility. Check provider
status and the original employer posting before applying.

## Accounts, privacy and security

- Sign-in is required by default. Set `RESUME_ANALYZER_REQUIRE_LOGIN=0` only
  for a private local development instance. On Streamlit Community Cloud, add
  `RESUME_ANALYZER_REQUIRE_LOGIN = "1"` to App settings > Secrets. Passwords
  are hashed with scrypt and a per-user random salt (standard library);
  usernames are validated; roles are `user`, `recruiter`, and `admin`, and
  only candidates/recruiters can be self-registered. The Recruiter Workspace
  is restricted to recruiter/admin accounts.
- History is isolated per account, and anonymous history access is denied.
  There is no admin UI; create an admin by calling
  `services.auth.register_user(..., role="admin")`.
- Uploaded resume files are processed in memory and **never written to disk**.
  The database stores only: candidate name, file name, scores, matched /
  missing skill names, and whether a job description was supplied (unknown for
  older records). It does not store resume text or job-description text. Analysis results held in
  the Streamlit session (including the parsed resume) live in server memory
  until the session ends.
- Uploads are limited by type (PDF/DOCX/TXT) and size (`RESUME_ANALYZER_MAX_UPLOAD_MB`).
- Logging never includes resume content.
- History can be deleted from the History page.
- Streamlit session data is cleared on sign-out and account changes. A newly
  selected resume invalidates the prior analysis and assistant conversation.
- Limits of this setup: SQLite and local sessions suit a single-user or
  small-team deployment. Streamlit Community Cloud's local filesystem is not
  durable storage, so account data and history may be lost on restarts or
  redeployments. There is no rate limiting, password reset, email verification,
  or audit log.

## Configuration

See `.env.example`. All variables are optional.

| Variable | Default | Meaning |
|---|---|---|
| `RESUME_ANALYZER_REQUIRE_LOGIN` | `1` | Require sign-in; disable only for private local development |
| `RESUME_ANALYZER_MAX_UPLOAD_MB` | `10` | Upload size limit |
| `RESUME_ANALYZER_LOG_LEVEL` | `INFO` | Logging level |
| `RESUME_ANALYZER_DB_DIR` | `./database` | Where the SQLite file lives |

## Docker

```bash
docker compose up --build      # app on http://localhost:8501
```

The image runs as a non-root user, stores the SQLite file on a named volume
(`/data`), and uses Streamlit's built-in `/_stcore/health` endpoint for its
health check. **The Docker files have not been built or run in the environment
where this project was developed** (no Docker available there) - verify the
build on your machine.

## Windows Application Control / blocked scikit-learn

Some Windows setups block individual compiled files with an error such as
`ImportError: DLL load failed while importing _liblinear: An Application
Control policy has blocked this file.` The app does not need that policy
changed. scikit-learn is optional at runtime:

| Feature | When scikit-learn's compiled modules are blocked |
|---|---|
| App start-up, navigation, parsing, sections, skills, ATS score | Unaffected (no scikit-learn) |
| Job Match, similarity, keyword/semantic scores, chat retrieval | Unaffected: a built-in NumPy TF-IDF with the same defaults gives the same scores (checked to ~1e-9 against scikit-learn) |
| Recruiter ranking, comparison, roadmap, builder (DOCX), interview, history, accounts | Unaffected |
| Model Evaluation | Works, using a built-in NumPy TF-IDF + logistic regression. The page says which engine ran and why. Its train/test split differs from scikit-learn's, so metrics can differ slightly (on the bundled demo dataset they are the same) |
| Semantic matching (optional) | Needs `sentence-transformers` and PyTorch, which have their own compiled files; if they are blocked or not installed the app uses TF-IDF similarity instead |
| PDF export | Needs `reportlab`; if unavailable the page says so and DOCX export still works |

scikit-learn is still used whenever it loads, so nothing changes on
machines without the restriction. **Model Evaluation > Environment check**
tests each component on your computer and shows what (if anything) is blocked.

How it is tested: `tests/blocked_native.py` injects Windows' exact error for
scikit-learn's compiled modules, and `tests/run_blocked.py` runs the whole
test suite under that block:

```bash
python tests/run_blocked.py liblinear   # only _liblinear and the other SVM modules blocked
python tests/run_blocked.py all         # scikit-learn and scipy entirely unusable
```

This is a simulation of the error, not a real Windows policy. If a policy
also blocks other compiled packages the app depends on (NumPy, pandas, lxml),
nothing here can work around that.

## Not implemented

This remains a Streamlit application. Paid LLM credentials,
PostgreSQL/S3 deployment, AWS configuration and error-monitoring services are
not enabled without the required provider account and credentials. A
light/dark theme switcher is implemented, and optional FastAPI/React code is
retained without replacing the Streamlit UI.

## Resume parsing

Supports PDF, DOCX and TXT. Text extraction failures (corrupted files,
encrypted PDFs, empty files, unsupported types, or scanned/image-only PDFs
with no selectable text) are caught and surfaced as a clear message in the
UI rather than crashing the app.

## Skill extraction & normalization

Skills are recognized from a maintained alias dictionary
(`services/skills_data.py`) — common spelling/formatting variants (e.g.
"scikit-learn" / "scikit learn" / "sklearn", "JavaScript" / "javascript")
normalize to one canonical skill, and each skill is grouped into a category
for display. This is a curated list, not an exhaustive skills database — it
covers common software/data-role skills and can be extended by adding
entries to `SKILL_TAXONOMY` in that file.

## Architecture

Resume PDF/DOCX/TXT
→ Text extraction (services/parser.py)
→ Section detection (services/sections.py)
→ Skill extraction & categorization (services/skills_data.py)
→ Structured resume profile (contact, sections, skills, projects,
  certifications, achievements)

Job description
→ Structured extraction: title, required/preferred skills, education,
  experience, tools, domain keywords (services/jd_analyzer.py)

Resume + Job
→ Skill matching
→ TF-IDF / optional semantic similarity
→ Explainable Job Match score + ATS Compatibility breakdown
→ Enhanced Job Fit Breakdown (diagnostic layer)
→ Prioritized skill gaps
→ Job recommendations
→ Resume improvements (bullet-point analysis)

Recruiter:
Multiple resumes → same pipeline → candidate ranking with alignment columns

Resume comparison (optional):
Two resumes → same pipeline run twice → side-by-side metric diff

Platform layer (services/ + ui/):
services/chat.py       grounded resume Q&A (TF-IDF retrieval + parsed fields)
services/interview.py  question generation + criteria-based answer feedback
services/roadmap.py    skill-gap learning plans
services/builder.py    editable resume model, DOCX/PDF export
services/auth.py       scrypt-hashed accounts, roles
services/database.py   SQLite history (+ users, per-user scoping, stats)
services/config.py     environment settings
ui/pages.py            Streamlit pages for the above;  ui/theme.py  styling
app.py                 sidebar navigation and the core analysis pages

## Testing

```bash
python -m py_compile app.py services/*.py ui/*.py
python -m unittest discover -s tests -v
```

The suite also re-runs itself in subprocesses with scikit-learn blocked (see
*Windows Application Control* above).

`tests/test_app_smoke.py` runs `app.py` page by page against a stand-in for
the Streamlit API, so the suite needs no browser and no Streamlit install. It
checks wiring (imports, session keys, every page in empty and populated
states, the upload-analyze-save flow, the sign-in gate); it does not check how
pages look - run `streamlit run app.py` for that.

Tests also cover accounts and password hashing, per-user history and
migration of older databases, the grounded chat, interview scoring, the
learning roadmap, resume export (DOCX/PDF round-trips), and configuration.

Tests cover: file parsing and error handling (PDF/DOCX/TXT, corrupted,
encrypted, empty, unsupported files), skill extraction and normalization,
section detection, ATS breakdown and check explanations, bullet-point issue
detection (including that no suggestion ever contains a fabricated number),
job description extraction, skill-gap prioritization, the enhanced job-fit
breakdown, resume version comparison, the ML training pipeline (including
missing/malformed/insufficient-dataset error handling), and the SQLite
history store.

## Run

Python 3.10+ recommended.

```bash
python -m venv .venv
```

Windows:
```bash
.venv\Scripts\activate
```

Install:
```bash
pip install -r requirements.txt
```

Optional semantic matching:
```bash
pip install -r requirements-semantic.txt
```

Run:
```bash
streamlit run app.py
```

## Important ML disclaimer

The bundled dataset is intentionally small and only demonstrates that the
training/evaluation pipeline works. Its metrics must NOT be presented as the
real-world accuracy of the product. For an academic research claim, replace
the demo data with a larger representative labeled dataset and document the
data collection, preprocessing, split strategy and evaluation.

The Job Match Score is an application-defined screening score, not a guaranteed
ATS-vendor score or hiring probability.

## Suggested resume entry

**AI-Powered Resume Analyzer & Job Recommendation System**  
Developed an NLP/ML recruitment assistant that extracts resume information,
matches candidate skills with job descriptions, generates explainable job-fit
scores, identifies skill gaps, recommends suitable roles, improves weak resume
bullets, and ranks multiple candidates for recruiter screening.

**Technologies:** Python, NLP, Scikit-learn, Streamlit, SQLite, PDF/DOCX Processing
