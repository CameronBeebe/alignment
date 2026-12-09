import tempfile
import unittest
from pathlib import Path

import pandas as pd

from alignment_word_audit import DRAW, WORD
from alignment_word_collect import CURRENT, METHODS, REPLACEMENTS, SCORES
from alignment_word_focus import OUT
from fulltext_rate import payload, unpack_jev
from alignment_word_results import current_summary, summarize
from rules import norm


class AlignmentWordAuditTest(unittest.TestCase):
    def test_word_family_includes_unrelated_uses_at_retrieval(self):
        for phrase in (
            "preference-aligned",
            "misalignment",
            "aligning features",
            "word alignments",
        ):
            self.assertRegex(norm(phrase), WORD)
        self.assertNotRegex(norm("AligneNet and aligner architectures"), WORD)

    def test_scope_and_stratum_weight_change_the_estimated_mix(self):
        frame = pd.DataFrame(
            {
                "stratum": ["narrow", "narrow", "broad", "broad"],
                "N_h": [20, 20, 80, 80],
                "n_h": [2] * 4,
                "alignment_relevance": [1, 1, 1, 0],
                "alignment_framing": [1, 0, 1, 1],
                "weights_primary": [1, 1, 0, 1],
                "external_primary": [0, 1, 1, 0],
                "weights": [1, 1, 0, 1],
                "supervision": [0, 1, 1, 0],
                "scaffolding": [0] * 4,
            }
        )
        result = summarize(frame, 0.5)["substantive_and_self_framed"]
        self.assertEqual(result["sampled"], 2)
        self.assertAlmostEqual(result["focus"]["weights"]["share"], 0.2)
        self.assertAlmostEqual(result["weight_to_runtime"]["ratio"], 0.25)

    def test_current_batch_and_graded_population_cross_check(self):
        questions = payload("jev", "title", "paper", "complete text", CURRENT)[
            "questions"
        ]
        self.assertEqual(len(questions), 69)
        self.assertTrue(set(REPLACEMENTS).isdisjoint(questions))
        self.assertTrue(set(REPLACEMENTS.values()).issubset(questions))
        self.assertEqual(
            {k for k, q in questions.items() if q["type"] == "score"}, set(METHODS)
        )
        original = pd.read_csv(SCORES)
        revised = pd.read_csv(OUT)
        scores = original.drop(columns=list(REPLACEMENTS)).merge(
            revised[["paper_id", *REPLACEMENTS.values()]],
            on="paper_id",
            validate="one_to_one",
        )
        answers = {k: {"noul": 0.6} for k in questions}
        graded = {
            "score": 3.8,
            "confidence": 0.7,
            "probabilities": {"0": 0, "1": 0, "2": 0, "3": 0.2, "4": 0.8},
        }
        for k in METHODS:
            answers[k] = graded
        parsed = unpack_jev(questions, answers)
        for k in METHODS:
            self.assertEqual(parsed[k], 3.8)
            self.assertEqual(parsed[f"{k}_confidence"], 0.7)
            for i in range(5):
                scores[f"{k}_p{i}"] = parsed[f"{k}_p{i}"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scores.csv"
            scores.to_csv(path, index=False)
            result = current_summary(DRAW, path)["substantive_and_self_framed"]
        self.assertEqual(result["sampled"], 30)
        self.assertAlmostEqual(result["weight_to_runtime"]["ratio"], 3.12, places=2)
        for key in METHODS:
            self.assertEqual(result["graded_cross_check"][key]["share"], 1)
