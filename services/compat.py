"""Runtime environment check: which optional components can actually load.

Some Windows policies (Application Control / WDAC, some antivirus products)
block individual compiled modules. Importing is the only reliable test, so
each component is probed with a real import - never at app start-up, only
when the user asks (importing sentence-transformers in particular is slow).
"""


def _probe(import_statement):
    try:
        exec(import_statement, {})
        return True, ""
    except Exception as e:  # ImportError, OSError, anything a blocked DLL raises
        return False, f"{type(e).__name__}: {e}"


COMPONENTS = [
    ("scikit-learn: text features (TF-IDF)", "from sklearn.feature_extraction.text import TfidfVectorizer",
     "Resume/job similarity and chat retrieval use the built-in NumPy TF-IDF, with identical scores."),
    ("scikit-learn: classifier (logistic regression)", "from sklearn.linear_model import LogisticRegression",
     "Model Evaluation trains with the built-in NumPy classifier; the split differs slightly, so metrics may differ."),
    ("Semantic matching (sentence-transformers)", "import sentence_transformers",
     "Semantic matching is unavailable and the app uses TF-IDF similarity instead. This is optional."),
    ("PDF export (reportlab)", "import reportlab",
     "PDF download in Resume Builder is unavailable; DOCX export still works."),
]


def environment_report():
    """List of {component, ok, detail, impact_if_unavailable}."""
    report = []
    for name, statement, impact in COMPONENTS:
        ok, detail = _probe(statement)
        report.append({"component": name, "ok": ok, "detail": detail, "impact_if_unavailable": impact})
    return report
