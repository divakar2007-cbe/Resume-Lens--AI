# Project Checklist

## Implemented and tested
- [x] Previous premium Streamlit UI restored as the primary design baseline
- [x] Persistent light/dark theme switcher using the previous design language
- [x] FastAPI/React enhancement code retained only as optional reference code; Streamlit remains primary
- [x] AIML Engineer – Artificial Intelligence and Machine Learning role and roadmap terminology
- [x] Optional evidence-grounded OpenAI-compatible assistant provider with retrieval fallback
- [x] Docker configuration restored to the Streamlit primary application
- [x] PDF/DOCX/TXT parsing with error handling (corrupt, encrypted, empty, oversized, scanned)
- [x] Structured extraction: contact, sections, skills (normalized + categorized), projects, certifications
- [x] Job description intelligence (title, required/preferred skills, education, experience)
- [x] Job Match score, ATS Compatibility score (application-defined) with explainable breakdown
- [x] Strengths, weaknesses, prioritized skill gaps, bullet-point analysis (never invents metrics)
- [x] TF-IDF matching and optional semantic matching
- [x] Recruiter workspace: ranking, search, filter, sort, candidate detail
- [x] Resume version comparison
- [x] Grounded resume Q&A (extractive, no LLM)
- [x] Resume builder with DOCX and PDF export
- [x] Skill roadmap with official-documentation links
- [x] Mock interview with criteria-based feedback
- [x] Dashboard with valid score averages, dated trends, current/latest resume detail, and read-only learning suggestions
- [x] Additive history migration records whether a job description was supplied; legacy rows remain unknown and preserved
- [x] Optional sign-in: scrypt password hashing, roles, per-user history
- [x] ML training/evaluation pipeline on a small demonstration dataset
- [x] Environment configuration, Dockerfile, docker-compose, .env.example
- [x] Runs without scikit-learn's compiled modules (Windows Application Control): lazy imports, NumPy TF-IDF and logistic-regression fallbacks, environment check
- [x] Previous premium dark UI: design system, hero home page, grouped sidebar, Talk-to-Resume workspace with evidence panel, live resume preview, explainable recruiter ranking, multi-version comparison, history timeline
- [x] UI components escape all resume-derived text; HTML checked for balance; custom components rendered and inspected in headless Chromium
- [x] Automated tests (run `python -m unittest discover -s tests -v`)
- [x] Streamlit server verified with an HTTP 200 response
- [x] Full suite verified after UI restoration: 227 tests passed (1 skipped)
- [x] Streamlit server verified on port 8501
- [x] Docker Compose configuration validated
- [x] Duplicate Explore feature cards removed from Home
- [x] Talk to Resume conversation uses full width; resume evidence and job-fit analysis remain available below it
- [x] Shared text wrapping, table overflow and mobile column rules added
- [x] Browser verification on desktop and mobile: Home, Dashboard, Talk to Resume, and Skill Roadmap
- [x] Final suite verified: 229 tests passed, 1 skipped

## Written but not verified in the development environment
- [ ] Real-browser check beyond the verified production build
- [ ] A real Windows machine with the blocking policy (tests inject the same error instead)
- [ ] `docker compose up --build` (Docker availability is environment-dependent)

## External or optional items
- [ ] PostgreSQL, S3 storage, AWS deployment and secrets-manager integration
- [ ] Live job-board integration (no legitimate listing API or credentials configured)
- [ ] Paid LLM provider account and credentials (provider support is implemented but optional)
- [ ] Error-monitoring integration, rate limiting, password reset and email verification

## Data caveat
- [ ] Replace the demonstration ML dataset with a large real labeled dataset before making any accuracy claim
