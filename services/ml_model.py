"""Demonstration ML pipeline: TF-IDF + logistic regression on the bundled
resume/job-fit dataset.

scikit-learn is imported lazily, only when training is requested, so the
rest of the application never depends on it. If scikit-learn (or one of its
compiled modules) can't be loaded - for example when Windows Application
Control blocks ``_liblinear`` - training transparently falls back to the
NumPy implementation in ``lite_ml`` and the result says which engine ran.
"""
from pathlib import Path

import pandas as pd

DATA=Path(__file__).resolve().parent.parent/"data"/"resume_job_fit.csv"

MIN_ROWS_PER_CLASS = 2  # smallest count that still allows a stratified split

_NOTE = ("This bundled dataset is a small demonstration dataset for verifying the ML pipeline. "
         "Do not present these metrics as production accuracy. For a research-grade result, "
         "replace it with a larger, representative labeled dataset.")


class MLModelError(Exception):
    """Raised when the ML pipeline cannot train/evaluate (missing, malformed,
    or insufficient dataset). Callers should catch this and show a friendly
    message instead of crashing on the underlying pandas/sklearn exception."""
    pass


def _load_dataset():
    if not DATA.exists():
        raise MLModelError(
            f"Dataset not found at '{DATA}'. Make sure data/resume_job_fit.csv "
            "is present before training the model."
        )

    try:
        df = pd.read_csv(DATA)
    except Exception as e:
        raise MLModelError(f"Could not read the dataset CSV ({e}).") from e

    if "text" not in df.columns or "label" not in df.columns:
        raise MLModelError(
            "Dataset is malformed: expected columns 'text' and 'label' "
            f"but found {list(df.columns)}."
        )

    df = df.dropna(subset=["text", "label"])
    if df.empty:
        raise MLModelError("Dataset has no usable rows after removing empty text/label values.")

    class_counts = df["label"].value_counts()
    if len(class_counts) < 2:
        raise MLModelError(
            "Dataset must contain at least two label classes (0 and 1) to train a classifier."
        )
    if (class_counts < MIN_ROWS_PER_CLASS).any():
        raise MLModelError(
            "Dataset is too small: each label class needs at least "
            f"{MIN_ROWS_PER_CLASS} rows to run a stratified train/test split. "
            f"Current counts: {class_counts.to_dict()}."
        )
    return df


def _train_with_sklearn(df):
    # Imported here, not at module level: importing scikit-learn's linear
    # models loads the compiled `_liblinear` module, which some Windows
    # policies block. ImportError/OSError is left to propagate to the caller.
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score,precision_score,recall_score,f1_score,confusion_matrix

    try:
        Xtr,Xte,ytr,yte=train_test_split(df["text"],df["label"],test_size=.30,random_state=42,stratify=df["label"])
        model=Pipeline([("tfidf",TfidfVectorizer(stop_words="english",ngram_range=(1,2))),("clf",LogisticRegression(max_iter=2000))])
        model.fit(Xtr,ytr); pred=model.predict(Xte)
    except Exception as e:
        raise MLModelError(f"Model training/evaluation failed: {e}") from e

    return {
        "accuracy":round(accuracy_score(yte,pred)*100,2),
        "precision":round(precision_score(yte,pred,zero_division=0)*100,2),
        "recall":round(recall_score(yte,pred,zero_division=0)*100,2),
        "f1":round(f1_score(yte,pred,zero_division=0)*100,2),
        "confusion_matrix":confusion_matrix(yte,pred).tolist(),
    }


def _train_with_numpy(df):
    from .lite_ml import train_and_evaluate_numpy
    if not set(df["label"].unique()) <= {0, 1}:
        raise MLModelError("Dataset labels must be 0 (no fit) and 1 (fit).")
    try:
        return train_and_evaluate_numpy(df["text"], df["label"].astype(int))
    except Exception as e:
        raise MLModelError(f"Model training/evaluation failed: {e}") from e


def train_and_evaluate():
    """Train and evaluate on the bundled dataset.

    Returns the metrics dict used by the UI, plus ``engine`` (which
    implementation ran) and ``engine_note`` (why a fallback was used, or "").
    """
    df = _load_dataset()
    try:
        metrics = _train_with_sklearn(df)
        engine, engine_note = "scikit-learn", ""
    except (ImportError, OSError) as e:
        # scikit-learn missing, or a compiled module blocked by the OS.
        metrics = _train_with_numpy(df)
        engine = "NumPy (built-in fallback)"
        engine_note = (f"scikit-learn's machine-learning modules could not be loaded here ({e}). "
                       "The model was trained with the built-in NumPy implementation instead. "
                       "Its train/test split differs from scikit-learn's, so metrics on this small "
                       "dataset may differ slightly.")
    metrics.update({"engine": engine, "engine_note": engine_note, "note": _NOTE})
    return metrics
