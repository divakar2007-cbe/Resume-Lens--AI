"""TF-IDF cosine similarity that works with or without scikit-learn.

scikit-learn is the preferred engine. Some Windows setups (Application
Control / WDAC policies) block parts of scikit-learn's compiled code, so if
the import fails for any reason this module transparently switches to a
NumPy implementation that follows scikit-learn's TfidfVectorizer defaults
(lower-casing, ``\\b\\w\\w+\\b`` tokens, English stop words, 1-2 grams,
smoothed idf, L2 normalisation). Both engines give the same scores.
"""
import re
from collections import Counter

import numpy as np

from ._stopwords import ENGLISH_STOP_WORDS

_TOKEN_RE = re.compile(r"(?u)\b\w\w+\b")
_sklearn_vectorizer = None  # cached class, or False when scikit-learn is unusable


def _get_sklearn_vectorizer():
    """Import TfidfVectorizer lazily; remember the outcome."""
    global _sklearn_vectorizer
    if _sklearn_vectorizer is None:
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            _sklearn_vectorizer = TfidfVectorizer
        except (ImportError, OSError):  # blocked or missing native module
            _sklearn_vectorizer = False
    return _sklearn_vectorizer or None


def engine_name():
    return "scikit-learn" if _get_sklearn_vectorizer() else "NumPy"


def _terms(text, ngram_range):
    tokens = [t for t in _TOKEN_RE.findall(text.lower()) if t not in ENGLISH_STOP_WORDS]
    lo, hi = ngram_range
    terms = []
    for n in range(lo, hi + 1):
        terms.extend(" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1))
    return terms


def tfidf_matrix(documents, ngram_range=(1, 2)):
    """Dense, L2-normalised TF-IDF matrix (rows = documents) via NumPy.

    Raises ValueError("empty vocabulary") like scikit-learn does.
    """
    counts = [Counter(_terms(d, ngram_range)) for d in documents]
    vocab = sorted(set().union(*counts)) if counts else []
    if not vocab:
        raise ValueError("empty vocabulary; the documents contain only stop words")
    index = {term: i for i, term in enumerate(vocab)}
    tf = np.zeros((len(documents), len(vocab)))
    for row, c in enumerate(counts):
        for term, n in c.items():
            tf[row, index[term]] = n
    df = (tf > 0).sum(axis=0)
    idf = np.log((1 + len(documents)) / (1 + df)) + 1.0     # smooth_idf=True
    weighted = tf * idf
    norms = np.linalg.norm(weighted, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return weighted / norms


def tfidf_cosine(query, documents, ngram_range=(1, 2)):
    """Cosine similarity (0-1) between ``query`` and each of ``documents``,
    with TF-IDF fitted on all of them together. Raises ValueError when the
    texts share no usable vocabulary."""
    docs = [query] + list(documents)
    vectorizer_cls = _get_sklearn_vectorizer()
    if vectorizer_cls is not None:
        matrix = vectorizer_cls(stop_words="english", ngram_range=ngram_range).fit_transform(docs)
        return [float(x) for x in (matrix[0] @ matrix[1:].T).toarray()[0]]
    matrix = tfidf_matrix(docs, ngram_range)
    return [float(x) for x in matrix[1:] @ matrix[0]]


def cosine(a, b):
    """Plain cosine similarity of two vectors (used for embeddings)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / denom) if denom else 0.0
