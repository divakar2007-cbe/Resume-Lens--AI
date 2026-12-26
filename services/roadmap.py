"""Personalized learning roadmap built from the prioritized skill gaps.

Resources are links to official documentation or well-known free courses.
They are starting points, not endorsements, and links should be re-checked
periodically because sites reorganize. No time estimates are given: how long
a skill takes varies too much from person to person to state honestly.
"""

RESOURCES = {
    "python": ("Python Tutorial (docs.python.org)", "https://docs.python.org/3/tutorial/",
               ["Core syntax, data structures and functions", "Modules and packages", "File handling and exceptions"],
               "Write a small command-line tool that reads a file and summarizes it."),
    "pandas": ("pandas: 10 minutes to pandas", "https://pandas.pydata.org/docs/user_guide/10min.html",
               ["DataFrames and Series", "Cleaning and filtering data", "Grouping and merging"],
               "Clean and analyze a public CSV dataset and write up three findings."),
    "numpy": ("NumPy: absolute beginners guide", "https://numpy.org/doc/stable/user/absolute_beginners.html",
              ["Arrays and indexing", "Vectorized operations", "Broadcasting"],
              "Re-implement a simple statistic or distance function using only NumPy."),
    "scikit-learn": ("scikit-learn user guide", "https://scikit-learn.org/stable/user_guide.html",
                     ["Train/test splits and pipelines", "Classification and regression models", "Evaluation metrics"],
                     "Train and evaluate a classifier on a public dataset; report precision/recall honestly."),
    "machine learning": ("scikit-learn user guide", "https://scikit-learn.org/stable/user_guide.html",
                         ["Supervised vs. unsupervised learning", "Overfitting and validation", "Feature engineering"],
                         "Build an end-to-end model on a public dataset and document the evaluation."),
    "deep learning": ("Dive into Deep Learning (d2l.ai)", "https://d2l.ai/",
                      ["Neural network basics and backpropagation", "CNNs or sequence models", "Training and regularization"],
                      "Train a small neural network on a public dataset and compare it with a simple baseline."),
    "pytorch": ("PyTorch tutorials", "https://pytorch.org/tutorials/",
                ["Tensors and autograd", "Building and training a model", "Datasets and data loaders"],
                "Re-implement one of your scikit-learn projects as a PyTorch model."),
    "tensorflow": ("TensorFlow tutorials", "https://www.tensorflow.org/tutorials",
                   ["Keras model building", "Training loops and callbacks", "Saving and loading models"],
                   "Train an image or text classifier on a public dataset."),
    "nlp": ("spaCy 101", "https://spacy.io/usage/spacy-101",
            ["Tokenization and text cleaning", "TF-IDF and embeddings", "Text classification or entity extraction"],
            "Build a small text classifier or keyword extractor on a public text dataset."),
    "sql": ("PostgreSQL tutorial", "https://www.postgresql.org/docs/current/tutorial.html",
            ["SELECT, WHERE, JOIN", "Aggregation and GROUP BY", "Designing simple tables"],
            "Model a small domain in SQL and write queries that answer five questions."),
    "git": ("Git documentation", "https://git-scm.com/doc",
            ["Commits, branches and merges", "Resolving conflicts", "Pull-request workflow"],
            "Keep one of your own projects in a repository with clear commits."),
    "github": ("GitHub getting started", "https://docs.github.com/en/get-started",
               ["Repositories and README files", "Issues and pull requests", "Actions basics"],
               "Publish a project with a clear README and a short usage section."),
    "docker": ("Docker get started", "https://docs.docker.com/get-started/",
               ["Images vs. containers", "Writing a Dockerfile", "Volumes and ports"],
               "Containerize one of your existing apps and document the run command."),
    "fastapi": ("FastAPI tutorial", "https://fastapi.tiangolo.com/tutorial/",
                ["Path and query parameters", "Request validation with Pydantic", "Serving a model behind an endpoint"],
                "Expose one of your models through a small REST API."),
    "rest api": ("FastAPI tutorial", "https://fastapi.tiangolo.com/tutorial/",
                 ["HTTP methods and status codes", "Request/response validation", "Authentication basics"],
                 "Build a small CRUD API and test it."),
    "flask": ("Flask tutorial", "https://flask.palletsprojects.com/en/stable/tutorial/",
              ["Routes and templates", "Forms", "Databases"], "Build a small data-driven web app."),
    "django": ("Django tutorial", "https://docs.djangoproject.com/en/stable/intro/tutorial01/",
               ["Models and migrations", "Views and templates", "The admin site"], "Build a small CRUD application."),
    "javascript": ("MDN JavaScript guide", "https://developer.mozilla.org/en-US/docs/Learn/JavaScript",
                   ["Language fundamentals", "DOM manipulation", "Asynchronous code"], "Build an interactive page without a framework."),
    "html": ("MDN: Learn web development", "https://developer.mozilla.org/en-US/docs/Learn",
             ["Semantic HTML", "Forms and accessibility"], "Build a responsive static page."),
    "css": ("MDN: Learn web development", "https://developer.mozilla.org/en-US/docs/Learn",
            ["Layout with flexbox and grid", "Responsive design"], "Rebuild a page layout from scratch."),
    "react": ("React: Learn", "https://react.dev/learn",
              ["Components and props", "State and effects", "Fetching data"], "Build a small dashboard that calls an API."),
    "node.js": ("Node.js: Learn", "https://nodejs.org/en/learn",
                ["Modules and the event loop", "Building a simple server"], "Build a small REST service."),
    "aws": ("AWS: Getting started", "https://aws.amazon.com/getting-started/",
            ["Core services (compute, storage, databases)", "IAM and least privilege"], "Deploy a small app and document the setup."),
    "linux": ("Linux Journey", "https://linuxjourney.com/",
              ["The shell and file system", "Permissions", "Processes and networking basics"], "Automate a repetitive task with a shell script."),
}

_PHASES = [
    ("High", "Phase 1 — Required by the job"),
    ("Medium", "Phase 2 — Nice to have"),
    ("Low", "Phase 3 — Worth knowing"),
]
_RESUME_NOTE = ("Add this to your resume only after you have genuinely used it in coursework, "
                "a project, or work.")


def _step(gap):
    skill = gap["skill"]
    entry = RESOURCES.get(skill)
    if entry:
        name, url, topics, practice = entry
        resource = {"name": name, "url": url}
    else:
        topics = [f"Core concepts of {skill}", f"Hands-on practice with {skill}"]
        practice, resource = f"Build a small project that uses {skill}.", None
    return {"skill": skill, "priority": gap["priority"], "why": gap["reason"],
            "what_to_learn": topics, "practice_idea": practice,
            "resource": resource, "resume_note": _RESUME_NOTE}


def build_learning_roadmap(skill_gap_priority):
    """Turn ``analysis["skill_gap_priority"]`` into ordered learning phases."""
    steps = [_step(g) for g in skill_gap_priority]
    phases = []
    for priority, title in _PHASES:
        in_phase = [s for s in steps if s["priority"] == priority]
        if in_phase:
            phases.append({"title": title, "steps": in_phase})
    return {"phases": phases, "total_skills": len(steps)}
