"""The NumPy TF-IDF engine must agree with scikit-learn's."""
import unittest

from services import textsim

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    HAVE_SKLEARN_TEXT = True
except Exception:  # blocked or not installed
    HAVE_SKLEARN_TEXT = False

PAIRS = [
    ("Python developer with SQL and machine learning experience building NLP models",
     "Junior Machine Learning Engineer with Python, Pandas, NumPy, scikit-learn, SQL and Git."),
    ("Built a resume analyzer using Python, scikit-learn and Streamlit with TF-IDF ranking.",
     "We need Python, Streamlit and ranking experience."),
    ("Completely unrelated cooking text about pasta", "Python SQL Docker"),
]


class TestNumpyEngine(unittest.TestCase):
    def test_identical_texts_have_similarity_one(self):
        m = textsim.tfidf_matrix(["python machine learning", "python machine learning"])
        self.assertAlmostEqual(float(m[0] @ m[1]), 1.0)

    def test_disjoint_texts_have_similarity_zero(self):
        m = textsim.tfidf_matrix(list(PAIRS[2]))
        self.assertAlmostEqual(float(m[0] @ m[1]), 0.0)

    def test_only_stop_words_raises_value_error_like_sklearn(self):
        with self.assertRaises(ValueError):
            textsim.tfidf_matrix(["the and of", "a an the"])

    def test_cosine_helper(self):
        self.assertAlmostEqual(textsim.cosine([1, 0], [1, 0]), 1.0)
        self.assertEqual(textsim.cosine([0, 0], [1, 0]), 0.0)

    def test_tfidf_cosine_returns_one_score_per_document(self):
        scores = textsim.tfidf_cosine("python sql", ["python", "docker", "sql python"])
        self.assertEqual(len(scores), 3)
        self.assertTrue(all(0.0 <= s <= 1.0 + 1e-9 for s in scores))


@unittest.skipUnless(HAVE_SKLEARN_TEXT, "scikit-learn TF-IDF is not loadable here")
class TestParityWithSklearn(unittest.TestCase):
    def test_scores_match_scikit_learn(self):
        for a, b in PAIRS:
            ours = textsim.tfidf_matrix([a, b])
            sk = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform([a, b])
            self.assertAlmostEqual(float(ours[0] @ ours[1]), float((sk[0] @ sk[1].T).toarray()[0][0]), places=9)

    def test_stop_word_list_matches_scikit_learn(self):
        from sklearn.feature_extraction._stop_words import ENGLISH_STOP_WORDS
        self.assertEqual(set(textsim.ENGLISH_STOP_WORDS), set(ENGLISH_STOP_WORDS))


if __name__ == "__main__":
    unittest.main()
