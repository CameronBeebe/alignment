"""Offline checks for draw isolation, billing and signed matched contrasts."""

import json, tempfile, unittest
from pathlib import Path
from decimal import Decimal
import pandas as pd
import numpy as np
from expansion_plan import verify, CORE, SIZES, audit
from expansion_results import efficiency, stratum, summary
from expansion_score import Ledger, CEILING, RESERVE
from alignment_word_compare import load, difference
from alignment_word_precision import labels


class ExpandedStudy(unittest.TestCase):
    def test_draw(self):
        rows = pd.DataFrame(verify())
        self.assertEqual(len(rows), 1571)
        self.assertEqual(rows.stratum.value_counts().to_dict(), SIZES)
        self.assertEqual(sum(CORE.values()), 840)
        self.assertTrue(
            (rows.groupby("stratum").N_h.first().astype(int).sum()) == 46858
        )

    def test_billing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a = Ledger(root)
            p = a.reserve("jev", "arxiv:0000.001", "sha")
            self.assertEqual(Ledger(root).amount["jev"], RESERVE["jev"])
            a.finish("jev", p, Decimal(".001"), "reported")
            self.assertEqual(Ledger(root).amount["jev"], Decimal(".001"))
            with self.assertRaises(ValueError):
                a.finish("jev", p, Decimal("0"), "reported")
            a.amount["qwen"] = CEILING["qwen"]
            with self.assertRaises(RuntimeError):
                a.reserve("qwen", "arxiv:0001.001", "sha")
            self.assertLess(sum(CEILING.values()) + Decimal("0.97"), Decimal("10"))

    def test_prior_matched_data(self):
        df = pd.read_csv(audit.OUT / "papers.csv")
        j, q = load(df, audit.OUT / "judge.csv")
        old = json.loads((audit.OUT / "estimates.json").read_text())
        result = summary(df)
        self.assertAlmostEqual(result["gap"], old["precision"]["gap"])
        self.assertEqual(result["eligible"], 240)
        self.assertEqual(result["strata"]["other_variant"]["eligible"], 42)
        self.assertAlmostEqual(efficiency(j, j)["paired_se"], 0)
        self.assertGreater(efficiency(j, q)["paired_se"], 0)
        self.assertAlmostEqual(
            difference(j, q)["gap_change"], summary(q)["gap"] - summary(j)["gap"]
        )

    def test_equality(self):
        rows = pd.DataFrame(
            dict(
                model=["one"] * 10,
                n_h=10,
                N_h=100,
                stratum="other_variant",
                behavior_alignment=1,
                authors_claim_alignment=1,
                parameter_focus=[0, 1] * 5,
                runtime_focus=[1, 0] * 5,
            )
        )
        d = stratum(rows)
        self.assertAlmostEqual(d["gap"], 0)
        self.assertAlmostEqual(d["ratio"], 1)
        self.assertAlmostEqual(d["p_two_sided"], 1)
        self.assertAlmostEqual(d["conditional_binomial_p"], 1)
        self.assertTrue(d["gap_ci95"][0] < 0 < d["gap_ci95"][1])

    def test_sensitivity(self):
        from expansion_sensitivity import analyze, OUT, signed_interval, reversal_check

        checks = analyze()
        self.assertEqual(checks, json.loads((OUT / "sensitivity.json").read_text()))
        broad = checks["broad_only"]
        lower = broad["lower_judgment_per_paper"]
        self.assertEqual((lower["updates_only"], lower["runtime_only"]), (54, 48))
        self.assertAlmostEqual(lower["signed_mean"], 6 / 1059)
        self.assertTrue(lower["ci95"][0] < 0 < lower["ci95"][1])
        self.assertEqual(broad["reversals_to_include_zero"], 8)
        self.assertEqual(broad["observed_jev_update_only_qwen_runtime_only"], 0)
        self.assertEqual(reversal_check(np.array([1, -1, 0]), 30), 0)
        for flips in (7, 8):
            signs = np.array([1] * (58 - flips) + [-1] * (25 + flips) + [0] * 976)
            self.assertEqual(signed_interval(signs, 43010)["ci95"][0] > 0, flips == 7)
        for gaps in checks["combined_gap_after_excluding_group"].values():
            self.assertEqual(len(gaps["category"]), 7)
            self.assertEqual(len(gaps["year"]), 6)
