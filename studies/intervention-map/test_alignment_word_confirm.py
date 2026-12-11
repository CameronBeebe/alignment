"""Offline checks. All test responses and outputs live in temporary directories."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pymupdf
import requests

from alignment_word_audit import DRAW
from alignment_word_checks import inspect
from alignment_word_collect import CURRENT, METHODS, collect
from alignment_word_confirm import DOMAIN, FROZEN, preflight, validate
from alignment_word_focus import OUT
from alignment_word_influence import influence
from alignment_word_report import render
from alignment_word_results import current_summary
from fulltext_sources import digest, extract_pdf, local_name, repair_padding
from master_jev import MODEL


class ConfirmatoryTest(unittest.TestCase):
    def test_title_fallback_requires_id_and_abstract(self):
        excerpt = "The methods below describe a controlled experiment. " * 7
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((40, 40), "Revised title\narXiv:2608.01473v1")
            for j in range(42):
                page.insert_text((40, 90 + j * 16), excerpt[:51])
            response = SimpleNamespace(content=pdf.tobytes(), url="test")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.txt"

            def check(pid, abstract):
                return extract_pdf(
                    response, "test", pid, "An unrelated original title", path, abstract
                )

            with self.assertRaises(ValueError):
                check("arxiv:2608.01474", excerpt)
            with self.assertRaises(ValueError):
                check("arxiv:2608.01473", "unrelated")
            self.assertFalse(path.exists())
            record = check("arxiv:2608.01473", excerpt)
            self.assertIn("embedded", record["verification"])
            self.assertIsNone(record["verified_title"])

    def test_large_padding_spanning_chunks(self):
        chunks = [
            b"Title" + b" " * 500,
            b" " * 524 + b"body\n",
            b" " * 20000,
            b"  notes",
        ]
        self.assertEqual(repair_padding(chunks), b"Title body\n notes")
        self.assertEqual(
            repair_padding([b"ab  cd", b"\n\n[Page 2]\n"]), b"ab  cd\n\n[Page 2]\n"
        )

    def test_model_list_can_contain_only_aliases(self):
        with patch.dict("os.environ", {"TYPESAFE_API_KEY": "test"}), patch(
            "requests.get"
        ) as get, patch("requests.post") as post:
            get.return_value.json.return_value = {"models": [{"name": "jev-latest"}]}
            preflight(True)
            get.return_value.raise_for_status.assert_called()
            post.assert_not_called()

    def test_network_failure_stops_before_scoring(self):
        with patch.dict("os.environ", {"TYPESAFE_API_KEY": "test"}), patch(
            "requests.get", side_effect=requests.ConnectionError("offline")
        ), patch("requests.post") as post:
            with self.assertRaises(requests.ConnectionError):
                preflight(True)
            post.assert_not_called()

    def test_frozen_draw_and_overlap(self):
        df, _ = validate(FROZEN)
        pilot = pd.read_csv(DRAW)
        self.assertEqual(
            df[df.paper_id.isin(pilot.paper_id)].stratum.tolist(), ["named_phrase"] * 3
        )
        with tempfile.TemporaryDirectory() as tmp:
            # Synthetic labels check arithmetic only. No scores enter the study.
            scores = pd.DataFrame(
                {
                    "paper_id": df.paper_id,
                    "behavior_alignment": 1,
                    "authors_claim_alignment": 1,
                    "parameter_focus": df.stratum.eq("named_phrase").astype(int),
                    "runtime_focus": df.stratum.eq("other_variant").astype(int),
                    "weights": 0,
                    "supervision": 0,
                    "scaffolding": 0,
                }
            )
            for method in METHODS:
                for i in range(5):
                    scores[f"{method}_p{i}"] = int(i == 3)
            path = Path(tmp) / "test.csv"
            scores.to_csv(path, index=False)
            summary = current_summary(FROZEN / "draw.csv", path)
            summary["excluding_pilot"] = current_summary(
                FROZEN / "draw.csv", path, exclude_pilot=True
            )
            report = render(
                dict(summary, papers=512, pages=512, pages_under_40_chars=0)
            )
            self.assertIn("0.10 (95% interval", report)
            self.assertIn("509 eligible papers", report)
            full = summary[DOMAIN]
            other = current_summary(FROZEN / "draw.csv", path, exclude_pilot=True)[
                DOMAIN
            ]
            self.assertEqual(full["sampled"], 512)
            self.assertAlmostEqual(full["weight_to_runtime"]["ratio"], 4133 / 43298)
            sample = df.merge(scores.assign(model=MODEL), on="paper_id")
            sample.loc[0, "model"] = None
            checks = inspect(sample)
            self.assertEqual(checks["observed_domain"]["eligible"], 511)
            lower, upper = checks["ratio_bounds_if_all_missing_are_eligible"]
            self.assertAlmostEqual(lower, (4133 - 4133 / 256) / (43298 + 4133 / 256))
            self.assertAlmostEqual(upper, 4133 / 43298)
            self.assertEqual(
                other["positive_by_stratum"],
                {"named_phrase": 253, "other_variant": 256},
            )
            self.assertAlmostEqual(other["weight_to_runtime"]["ratio"], 4101 / 43266)
            self.assertEqual(
                other["graded_cross_check"]["runtime_centrality"]["share"], 1
            )
            scores.iloc[:-1].to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "Incomplete stratified sample"):
                current_summary(FROZEN / "draw.csv", path)

    def test_one_cached_call_per_id(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            "os.environ", {"TYPESAFE_API_KEY": "test"}
        ), patch("requests.post") as post, patch(
            "requests.get", side_effect=AssertionError
        ):
            work = Path(tmp)
            draw = work / "draw.csv"
            frame = pd.read_csv(FROZEN / "draw.csv").head(6)
            frame.to_csv(draw, index=False)
            texts = work / "texts"
            texts.mkdir()
            for pid in frame.paper_id:
                raw = pid.encode()
                body = texts / (local_name(pid) + ".txt")
                body.write_bytes(raw)
                body.with_suffix(".json").write_text(
                    json.dumps(
                        dict(
                            paper_id=pid,
                            text_sha256=digest(raw),
                            pdf_sha256="test",
                            url="test",
                            pages=1,
                            pages_under_40_chars=0,
                        )
                    )
                )
            answers = {k: {"noul": 0.5} for k in CURRENT}
            for key in METHODS:
                answers[key] = {
                    "score": 3,
                    "confidence": 1,
                    "probabilities": {str(i): int(i == 3) for i in range(5)},
                }
            post.return_value.status_code = 200
            post.return_value.json.return_value = {
                "model": MODEL,
                "answers": answers,
                "usage": {},
            }
            for _ in range(2):
                collect(work, draw=draw, workers=2)
            self.assertEqual(post.call_count, 6)
            self.assertEqual(
                pd.read_csv(work / "alignment_word_v2_scores.csv").paper_id.tolist(),
                frame.paper_id.tolist(),
            )

    def test_influence(self):
        table = influence(DRAW, OUT)
        self.assertEqual(len(table), 30)
        self.assertAlmostEqual(table.fraction_of_weight_total.sum(), 1)
        self.assertAlmostEqual(table.fraction_of_runtime_total.sum(), 1)
        row = table.set_index("paper_id").loc["arxiv:2609.04665"]
        self.assertAlmostEqual(
            row.fraction_of_runtime_total, 43298 / (43298 + 2 * 4133)
        )
        self.assertAlmostEqual(
            row.ratio_if_out_of_scope, (18 * 4133 + 2 * 43298) / (2 * 4133)
        )
