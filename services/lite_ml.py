"""NumPy-only text classifier used when scikit-learn's compiled modules can't
be loaded (for example when Windows Application Control blocks them).

It mirrors the scikit-learn pipeline in ``ml_model``: TF-IDF features and
L2-regularised logistic regression (C=1, intercept not penalised), solved
with Newton's method. The objective is convex, so this reaches the same
optimum scikit-learn's solver does. Only the train/test split differs: it is
a deterministic stratified split of its own, so metrics can differ slightly
from the scikit-learn engine on a dataset this small.
"""
from collections import Counter

import numpy as np

from .textsim import _terms


def stratified_split(labels, test_size=0.30, seed=42):
    """Return (train_idx, test_idx), keeping each class's share in both sets."""
    labels = np.asarray(labels)
    rng = np.random.RandomState(seed)
    train, test = [], []
    for cls in np.unique(labels):
        idx = rng.permutation(np.where(labels == cls)[0])
        n_test = max(1, int(round(len(idx) * test_size)))
        n_test = min(n_test, len(idx) - 1)        # keep >= 1 training row per class
        test.extend(idx[:n_test])
        train.extend(idx[n_test:])
    return np.array(sorted(train)), np.array(sorted(test))


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35, 35)))


def fit_logistic(X, y, C=1.0, max_iter=100, tol=1e-9):
    """Minimise 0.5*||w||^2 + C * sum(log-loss); the intercept is unpenalised.
    Returns (weights, intercept)."""
    n, d = X.shape
    A = np.hstack([X, np.ones((n, 1))])
    theta = np.zeros(d + 1)
    ridge = np.ones(d + 1)
    ridge[-1] = 1e-8                                # tiny term keeps the Hessian invertible

    def objective(t):
        z = A @ t
        loss = np.logaddexp(0, z) - y * z
        return 0.5 * np.sum((ridge * t) * t) + C * loss.sum()

    current = objective(theta)
    for _ in range(max_iter):
        p = _sigmoid(A @ theta)
        grad = C * (A.T @ (p - y)) + ridge * theta
        hess = C * (A.T * (p * (1 - p))) @ A + np.diag(ridge)
        step = np.linalg.solve(hess, grad)
        scale = 1.0
        while scale > 1e-6:                         # step-halving safeguard
            candidate = theta - scale * step
            value = objective(candidate)
            if value <= current:
                break
            scale /= 2
        else:
            break
        theta, improvement, current = candidate, current - value, value
        if improvement < tol and np.linalg.norm(grad) < 1e-6:
            break
    return theta[:-1], float(theta[-1])


def classification_metrics(y_true, y_pred):
    """Accuracy/precision/recall/F1 (positive class = 1) and the confusion
    matrix [[TN, FP], [FN, TP]], as percentages, rounded like ``ml_model``."""
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "accuracy": round((tp + tn) / len(y_true) * 100, 2),
        "precision": round(precision * 100, 2),
        "recall": round(recall * 100, 2),
        "f1": round(f1 * 100, 2),
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }


def train_and_evaluate_numpy(texts, labels, test_size=0.30, seed=42):
    """TF-IDF + logistic regression with a held-out test set, NumPy only.

    TF-IDF is fitted on the training split only (no test-set leakage).
    """
    texts, labels = list(texts), np.asarray(labels, dtype=int)
    train_idx, test_idx = stratified_split(labels, test_size, seed)
    train_texts = [texts[i] for i in train_idx]
    test_texts = [texts[i] for i in test_idx]

    # Vocabulary and idf come from the training rows only; test rows are
    # projected onto them, so nothing from the test set leaks into training.
    train_counts = [Counter(_terms(t, (1, 2))) for t in train_texts]
    vocab = sorted(set().union(*train_counts))
    if not vocab:
        raise ValueError("empty vocabulary; the training texts contain only stop words")
    index = {term: i for i, term in enumerate(vocab)}

    def counts_matrix(counters):
        m = np.zeros((len(counters), len(vocab)))
        for r, c in enumerate(counters):
            for term, n in c.items():
                if term in index:
                    m[r, index[term]] = n
        return m

    tf_train = counts_matrix(train_counts)
    df = (tf_train > 0).sum(axis=0)
    idf = np.log((1 + len(train_texts)) / (1 + df)) + 1.0

    def features(tf):
        w = tf * idf
        norms = np.linalg.norm(w, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return w / norms

    X_train = features(tf_train)
    X_test = features(counts_matrix([Counter(_terms(t, (1, 2))) for t in test_texts]))
    weights, bias = fit_logistic(X_train, labels[train_idx].astype(float))
    predictions = (X_test @ weights + bias > 0).astype(int)
    return classification_metrics(labels[test_idx], predictions)
