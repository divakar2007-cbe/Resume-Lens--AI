"""Mock interview: question generation and transparent answer feedback.

Questions come from a fixed bank plus templates filled with what the resume
actually says (its listed projects and skills). Feedback is rule-based and
shows exactly which criteria were met - it is practice guidance, not a
prediction of how a real interviewer would score an answer. It never suggests
inventing results.
"""
import re

from .parser import extract_skills

ROLES = ["AIML Engineer – Artificial Intelligence and Machine Learning",
         "Machine Learning Engineer", "Python Developer", "Data Analyst",
         "Full Stack Developer", "Cybersecurity Analyst", "Backend Developer",
         "Cloud Engineer", "General / Fresher"]
CATEGORIES = ["Technical", "HR", "Project", "Experience"]

TECHNICAL_BANK = {
    "AIML Engineer – Artificial Intelligence and Machine Learning": [
        ("Explain the difference between AI, machine learning and deep learning.",
         ["ai", "machine learning", "data", "model", "deep learning", "neural", "learn"]),
        ("How do you prevent overfitting in a neural network?",
         ["regulariz", "dropout", "validation", "cross-validation", "early stopping", "more data"]),
        ("How would you evaluate a machine-learning model?",
         ["precision", "recall", "f1", "accuracy", "confusion", "cross-validation", "baseline"]),
    ],
    "Machine Learning Engineer": [
        ("What is overfitting and how can you reduce it?",
         ["overfit", "regulariz", "validation", "cross-validation", "more data", "dropout", "early stopping", "simpler model"]),
        ("Explain precision, recall and F1-score. When would you prefer recall?",
         ["precision", "recall", "f1", "false positive", "false negative", "imbalanced", "threshold"]),
        ("How do you split data for training and evaluation, and why?",
         ["train", "test", "validation", "leak", "stratif", "random", "cross-validation"]),
        ("What is the difference between supervised and unsupervised learning?",
         ["label", "supervised", "unsupervised", "cluster", "classification", "regression"]),
        ("How does TF-IDF represent text?",
         ["term frequency", "inverse document", "weight", "vector", "common words", "rare"]),
    ],
    "Python Developer": [
        ("What is the difference between a list and a tuple?",
         ["mutable", "immutable", "tuple", "list", "hashable", "performance"]),
        ("How do exceptions work in Python and when would you define your own?",
         ["try", "except", "finally", "raise", "custom", "exception"]),
        ("What are decorators and where might you use one?",
         ["function", "wrap", "decorator", "logging", "authentication", "cache"]),
        ("How would you structure and test a small Python project?",
         ["module", "package", "unittest", "pytest", "test", "virtual environment", "requirements"]),
        ("What is a generator and why use one?",
         ["yield", "lazy", "memory", "iterator", "generator"]),
    ],
    "Data Analyst": [
        ("How do you handle missing values in a dataset?",
         ["missing", "impute", "drop", "mean", "median", "null", "domain"]),
        ("Explain the difference between INNER JOIN and LEFT JOIN.",
         ["inner", "left", "join", "match", "null", "rows"]),
        ("How would you check whether a metric change is meaningful?",
         ["sample", "significan", "variance", "baseline", "confidence", "test"]),
        ("What makes a good data visualization?",
         ["audience", "clear", "label", "axis", "chart", "comparison"]),
        ("How do you validate the quality of a new dataset?",
         ["duplicate", "missing", "outlier", "schema", "range", "consistent"]),
    ],
    "Full Stack Developer": [
        ("What happens between typing a URL and seeing a page?",
         ["dns", "http", "server", "request", "response", "browser", "render"]),
        ("What is the difference between REST and GraphQL?",
         ["rest", "graphql", "endpoint", "query", "over-fetch", "schema"]),
        ("How do you keep a web application secure?",
         ["authentication", "authorization", "validation", "injection", "https", "xss", "password"]),
        ("How does state management work in a front-end framework?",
         ["state", "props", "component", "store", "render", "update"]),
        ("How would you design a simple database schema for a to-do app?",
         ["table", "user", "primary key", "foreign key", "relationship", "index"]),
    ],
    "General / Fresher": [
        ("What is the difference between a process and a thread?",
         ["process", "thread", "memory", "concurrent", "share", "context"]),
        ("What is version control and why do teams use it?",
         ["git", "branch", "merge", "history", "collaborat", "commit"]),
        ("Explain the difference between an array and a linked list.",
         ["array", "linked list", "index", "pointer", "insert", "memory"]),
        ("What is Big-O notation?",
         ["complexity", "time", "space", "growth", "worst case", "input size"]),
        ("How do you approach debugging a problem you have never seen?",
         ["reproduce", "isolate", "log", "hypothes", "test", "read"]),
    ],
}
HR_BANK = [
    "Tell me about yourself.",
    "Why are you interested in this role?",
    "Describe a time you worked in a team and faced a disagreement.",
    "What is a weakness you are actively working on?",
    "Describe a time you had to learn something quickly.",
    "Where do you want to be in a few years?",
]
_STAR = {
    "situation": ["when i", "at the time", "in my", "during", "while", "the problem", "the situation", "context"],
    "task": ["my task", "my role", "i was responsible", "i needed to", "goal", "objective", "we had to"],
    "action": ["i built", "i wrote", "i designed", "i implemented", "i decided", "i used", "i led", "i created", "i tested", "i analyzed", "i learned", "i asked"],
    "result": ["result", "as a result", "outcome", "improved", "reduced", "increased", "achieved", "learned that", "delivered", "finished", "completed"],
}
_CONNECTORS = ["because", "therefore", "so that", "first", "then", "finally", "however", "for example", "for instance", "which means"]
_UNSURE = re.compile(r"^\s*(i\s+(do\s*not|don't|dont)\s+know|no\s+idea|not\s+sure|idk|pass)\W*$", re.I)


def generate_questions(resume, role="General / Fresher", categories=None, per_category=2):
    """Build a question list. Project/experience questions quote the
    candidate's own listed projects and skills; if there are none, those
    categories are skipped rather than filled with made-up context."""
    categories = categories or CATEGORIES
    role = role if role in TECHNICAL_BANK else "General / Fresher"
    questions = []

    def add(category, text, focus=None):
        questions.append({"id": f"q{len(questions) + 1}", "category": category,
                          "question": text, "focus_terms": focus or []})

    if "Technical" in categories:
        for text, focus in TECHNICAL_BANK[role][:per_category]:
            add("Technical", text, focus)
    if "HR" in categories:
        for text in HR_BANK[:per_category]:
            add("HR", text)
    if "Project" in categories:
        for project in (resume.get("projects") or [])[:per_category]:
            short = project if len(project) <= 110 else project[:107] + "..."
            add("Project", f"Walk me through this project from your resume: \"{short}\" "
                           "What was your own contribution, and what would you improve?")
    if "Experience" in categories:
        for skill in (resume.get("skills") or [])[:per_category]:
            add("Experience", f"Your resume lists {skill}. Describe a specific situation where you used it.")
    return questions


def _words(text):
    return re.findall(r"[A-Za-z0-9'+#.-]+", text)


def evaluate_answer(question, answer):
    """Score one answer against visible criteria. Returns a dict with a
    0-100 score, per-criterion results and plain-language feedback."""
    text = (answer or "").strip()
    low = text.lower()
    if not text or _UNSURE.match(text):
        return {"score": 0, "criteria": [], "strengths": [],
                "improvements": ["No answer was given. Even a partial answer helps: state what you do know, "
                                 "then say how you would find out the rest."],
                "category": question["category"]}

    n_words = len(_words(text))
    criteria = []

    def crit(name, weight, fraction, met_note, missed_note):
        fraction = max(0.0, min(1.0, fraction))
        criteria.append({"name": name, "weight": weight, "earned": round(weight * fraction, 1),
                         "met": fraction >= 0.8, "note": met_note if fraction >= 0.8 else missed_note})

    crit("Depth", 25, 1.0 if n_words >= 40 else (0.5 if n_words >= 20 else 0.0),
         f"{n_words} words gives enough room to explain.",
         f"Only {n_words} words - aim for roughly 40-150 words that explain your reasoning.")

    if question["category"] == "Technical":
        terms = question.get("focus_terms", [])
        hits = [t for t in terms if t in low]
        needed = 3 if len(terms) >= 3 else max(1, len(terms))
        crit("Key concepts", 45, len(hits) / needed,
             f"Covered key ideas: {', '.join(hits[:5])}.",
             "Few expected concepts appeared"
             + (f" (you covered {len(hits)}). Revisit the topic and name the core ideas explicitly." if hits
                else ". Revisit the topic and name the core ideas explicitly."))
        crit("Reasoning", 15, 1.0 if any(c in low for c in _CONNECTORS) else 0.0,
             "You connected ideas with reasoning words.",
             "Link your points with 'because', 'for example' or 'therefore' so the reasoning is visible.")
        crit("Concrete example", 15, 1.0 if (extract_skills(low) or "for example" in low or "for instance" in low) else 0.0,
             "You grounded the answer with a tool or example.",
             "Add a concrete example or tool you have actually used.")
    else:
        star_hits = [k for k, cues in _STAR.items() if any(c in low for c in cues)]
        crit("Structure (situation, task, action, result)", 35, len(star_hits) / 4,
             "Your answer covers: " + ", ".join(star_hits) + ".",
             "Missing parts of the situation-task-action-result structure: "
             + ", ".join(k for k in _STAR if k not in star_hits) + ".")
        crit("Specifics", 20, 1.0 if extract_skills(low) or re.search(r"\b(project|team|client|course|dataset|app)\b", low) else 0.0,
             "You named something concrete.",
             "Name the specific project, tool or course involved.")
        crit("Outcome", 20, 1.0 if re.search(r"\d", text) or any(c in low for c in _STAR["result"]) else 0.0,
             "You described an outcome.",
             "Describe what happened as a result. Add a number only if you genuinely have one.")

    score = round(sum(c["earned"] for c in criteria))
    return {"score": max(0, min(100, score)), "criteria": criteria, "category": question["category"],
            "strengths": [c["note"] for c in criteria if c["met"]],
            "improvements": [c["note"] for c in criteria if not c["met"]]}


def summarize_session(evaluations):
    """Aggregate per-answer evaluations into an overall performance summary."""
    answered = [e for e in evaluations if e]
    if not answered:
        return {"answered": 0, "average": None, "by_category": {}, "focus_areas": []}
    by_cat = {}
    for e in answered:
        by_cat.setdefault(e["category"], []).append(e["score"])
    missed = {}
    for e in answered:
        for c in e["criteria"]:
            if not c["met"]:
                missed[c["name"]] = missed.get(c["name"], 0) + 1
    focus = [name for name, _ in sorted(missed.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    return {"answered": len(answered),
            "average": round(sum(e["score"] for e in answered) / len(answered)),
            "by_category": {k: round(sum(v) / len(v)) for k, v in by_cat.items()},
            "focus_areas": focus}
