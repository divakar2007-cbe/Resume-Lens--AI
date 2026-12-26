"""Tests for the learning roadmap and mock-interview modules."""
import json
import unittest

from services.interview import (CATEGORIES, ROLES, evaluate_answer, generate_questions,
                                summarize_session)
from services.roadmap import build_learning_roadmap

GAPS = [
    {"skill": "deep learning", "priority": "High", "reason": "Required but not shown."},
    {"skill": "docker", "priority": "Medium", "reason": "Nice to have."},
    {"skill": "cobol", "priority": "Low", "reason": "Appears relevant."},
]


class TestRoadmap(unittest.TestCase):
    def test_phases_are_ordered_by_priority(self):
        titles = [p["title"] for p in build_learning_roadmap(GAPS)["phases"]]
        self.assertTrue(titles[0].startswith("Phase 1"))
        self.assertEqual(len(titles), 3)

    def test_known_skill_has_official_resource(self):
        step = build_learning_roadmap(GAPS[:1])["phases"][0]["steps"][0]
        self.assertTrue(step["resource"]["url"].startswith("https://"))

    def test_unknown_skill_has_no_invented_link(self):
        step = build_learning_roadmap(GAPS[2:])["phases"][0]["steps"][0]
        self.assertIsNone(step["resource"])

    def test_resume_note_never_says_to_add_unlearned_skills(self):
        for phase in build_learning_roadmap(GAPS)["phases"]:
            for step in phase["steps"]:
                self.assertIn("only after you have genuinely used it", step["resume_note"])

    def test_no_time_estimates_are_fabricated(self):
        text = json.dumps(build_learning_roadmap(GAPS)).lower()
        self.assertNotRegex(text, r"\b\d+\s*(weeks?|months?|days?|hours?)\b")

    def test_empty_gaps(self):
        self.assertEqual(build_learning_roadmap([])["phases"], [])


RESUME = {"projects": ["Built a resume analyzer with Python"], "skills": ["python", "sql"]}


class TestQuestionGeneration(unittest.TestCase):
    def test_all_categories_generated(self):
        cats = {q["category"] for q in generate_questions(RESUME, "Machine Learning Engineer")}
        self.assertEqual(cats, set(CATEGORIES))

    def test_project_questions_quote_the_resume(self):
        qs = [q for q in generate_questions(RESUME) if q["category"] == "Project"]
        self.assertIn("resume analyzer", qs[0]["question"])

    def test_no_projects_means_no_project_questions(self):
        qs = generate_questions({"projects": [], "skills": []})
        self.assertFalse([q for q in qs if q["category"] in ("Project", "Experience")])

    def test_every_role_has_technical_questions(self):
        for role in ROLES:
            self.assertTrue([q for q in generate_questions({}, role, ["Technical"])])

    def test_unknown_role_falls_back(self):
        self.assertTrue(generate_questions({}, "Astronaut", ["Technical"]))


TECH_Q = {"category": "Technical", "question": "What is overfitting?",
          "focus_terms": ["overfit", "regulariz", "validation", "dropout"]}
HR_Q = {"category": "HR", "question": "Describe a time you worked in a team.", "focus_terms": []}


class TestEvaluation(unittest.TestCase):
    def test_empty_and_idk_score_zero(self):
        self.assertEqual(evaluate_answer(TECH_Q, "")["score"], 0)
        self.assertEqual(evaluate_answer(TECH_Q, "I don't know")["score"], 0)

    def test_strong_technical_answer_beats_weak_one(self):
        strong = ("Overfitting happens when a model memorizes training data, so it performs poorly on new data. "
                  "For example, I reduce it with regularization, dropout and cross-validation, because validation "
                  "scores show the gap. I used scikit-learn to compare models and then picked the simpler one.")
        weak = "It is when the model is bad."
        self.assertGreater(evaluate_answer(TECH_Q, strong)["score"], evaluate_answer(TECH_Q, weak)["score"] + 40)

    def test_star_structure_is_rewarded(self):
        star = ("During my course project, our team disagreed on the approach. My role was to compare options, "
                "so I built two prototypes and tested both. As a result we chose the faster one and finished on time.")
        self.assertGreater(evaluate_answer(HR_Q, star)["score"], evaluate_answer(HR_Q, "We argued and it was fine.")["score"])

    def test_score_always_in_range(self):
        for text in ["x", "word " * 500, "I built 3 apps. As a result 100% improved."]:
            self.assertTrue(0 <= evaluate_answer(HR_Q, text)["score"] <= 100)

    def test_feedback_never_tells_user_to_invent_numbers(self):
        out = evaluate_answer(HR_Q, "I helped the team.")
        text = " ".join(out["improvements"]).lower()
        self.assertNotRegex(text, r"\d+\s*%")
        self.assertIn("only if you genuinely have one", text)

    def test_criteria_weights_sum_to_100(self):
        for q in (TECH_Q, HR_Q):
            self.assertEqual(sum(c["weight"] for c in evaluate_answer(q, "some answer text here")["criteria"]), 100)

    def test_summary(self):
        evals = [evaluate_answer(TECH_Q, "short"), evaluate_answer(HR_Q, "also short")]
        summary = summarize_session(evals)
        self.assertEqual(summary["answered"], 2)
        self.assertIn("Technical", summary["by_category"])
        self.assertTrue(summary["focus_areas"])
        self.assertEqual(summarize_session([])["answered"], 0)


if __name__ == "__main__":
    unittest.main()
