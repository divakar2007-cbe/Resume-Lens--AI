"""NumPy fallback classifier, and ml_model's automatic switch to it."""
import unittest
from unittest import mock

import numpy as np

import services.ml_model as ml_model
from services import lite_ml

try:
    from sklearn.linear_model import LogisticRegression
    HAVE_SKLEARN_ML = True
except Exception:  # _liblinear blocked, or scikit-learn missing
    HAVE_SKLEARN_ML = False


class TestLiteMl(unittest.TestCase):
    def test_split_is_stratified_deterministic_and_disjoint(self):
        labels = np.array([0] * 17 + [1] * 13)
        tr1, te1 = lite_ml.stratified_split(labels)
        tr2, te2 = lite_ml.stratified_split(labels)
        self.assertTrue((tr1 == tr2).all() and (te1 == te2).all())
        self.assertFalse(set(tr1) & set(te1))
        self.assertEqual(len(tr1) + len(te1), 30)
        self.assertEqual(set(labels[te1]), {0, 1})
        self.assertEqual(set(labels[tr1]), {0, 1})

    def test_logistic_separates_simple_data(self):
        X = np.array([[1.0, 0], [0.9, 0.1], [0, 1.0], [0.1, 0.9]])
        y = np.array([1.0, 1.0, 0.0, 0.0])
        w, b = lite_ml.fit_logistic(X, y)
        self.assertEqual(list(((X @ w + b) > 0).astype(int)), [1, 1, 0, 0])

    def test_metrics(self):
        m = lite_ml.classification_metrics([1, 1, 0, 0, 1], [1, 0, 0, 1, 1])
        self.assertEqual(m["confusion_matrix"], [[1, 1], [1, 2]])
        self.assertEqual(m["accuracy"], 60.0)
        self.assertEqual(m["precision"], 66.67)
        self.assertEqual(m["recall"], 66.67)

    def test_metrics_with_no_positive_predictions_do_not_divide_by_zero(self):
        m = lite_ml.classification_metrics([1, 0], [0, 0])
        self.assertEqual((m["precision"], m["recall"], m["f1"]), (0.0, 0.0, 0.0))

    @unittest.skipUnless(HAVE_SKLEARN_ML, "scikit-learn LogisticRegression is not loadable here")
    def test_reaches_the_same_optimum_as_scikit_learn(self):
        import pandas as pd
        from sklearn.feature_extraction.text import TfidfVectorizer
        df = pd.read_csv(ml_model.DATA)
        X = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform(df.text).toarray()
        y = df.label.values.astype(float)
        w, b = lite_ml.fit_logistic(X, y)
        sk = LogisticRegression(max_iter=2000).fit(X, y)
        self.assertLess(float(np.abs(w - sk.coef_[0]).max()), 5e-3)
        self.assertTrue(((X @ w + b > 0).astype(int) == sk.predict(X)).all())


class TestAutomaticFallback(unittest.TestCase):
    BLOCKED = ImportError("DLL load failed while importing _liblinear: "
                          "An Application Control policy has blocked this file.")

    def test_blocked_scikit_learn_falls_back_to_numpy_and_says_so(self):
        with mock.patch.object(ml_model, "_train_with_sklearn", side_effect=self.BLOCKED):
            m = ml_model.train_and_evaluate()
        self.assertEqual(m["engine"], "NumPy (built-in fallback)")
        self.assertIn("_liblinear", m["engine_note"])
        for key in ("accuracy", "precision", "recall", "f1"):
            self.assertTrue(0 <= m[key] <= 100)
        self.assertEqual(len(m["confusion_matrix"]), 2)
        self.assertIn("demonstration dataset", m["note"])

    def test_os_error_from_blocked_dll_also_falls_back(self):
        with mock.patch.object(ml_model, "_train_with_sklearn", side_effect=OSError("blocked")):
            self.assertEqual(ml_model.train_and_evaluate()["engine"], "NumPy (built-in fallback)")

    def test_dataset_problems_are_still_reported_not_hidden_by_fallback(self):
        with mock.patch.object(ml_model, "DATA", ml_model.DATA.parent / "missing.csv"):
            with self.assertRaises(ml_model.MLModelError):
                ml_model.train_and_evaluate()

    def test_real_training_failure_is_not_mistaken_for_a_blocked_dll(self):
        with mock.patch.object(ml_model, "_train_with_sklearn", side_effect=ml_model.MLModelError("boom")):
            with self.assertRaises(ml_model.MLModelError):
                ml_model.train_and_evaluate()

    def test_normal_run_reports_engine_and_no_fallback_note(self):
        m = ml_model.train_and_evaluate()
        self.assertIn(m["engine"], ("scikit-learn", "NumPy (built-in fallback)"))
        if m["engine"] == "scikit-learn":
            self.assertEqual(m["engine_note"], "")


if __name__ == "__main__":
    unittest.main()
