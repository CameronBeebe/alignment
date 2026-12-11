"""Offline regression checks for the released blinded audit and budget guard."""

import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import alignment_word_judge as judge
from alignment_word_compare import load, compare, difference
from alignment_word_review import packet
from alignment_word_precision import labels


class SecondReview(unittest.TestCase):
    def test_strict_booleans(self):
        valid = dict.fromkeys(judge.RUBRIC, True)
        self.assertEqual(judge.decode(json.dumps(valid)), valid)
        for obj in ({}, dict(valid, runtime_focus=1), dict(valid, extra=False)):
            with self.assertRaises(ValueError):
                judge.decode(json.dumps(obj))

    def test_reserve_and_resume(self):
        with tempfile.TemporaryDirectory() as d, patch.object(
            judge, "CACHE", Path(d)
        ), patch.object(judge.requests, "post") as post, patch.dict(
            "os.environ", {"OPENROUTER_API_KEY": "fake"}
        ):
            row = dict.fromkeys(judge.FIELDS, "x")
            row.update(paper_id="arxiv:0000.00111", request={})
            with patch.object(judge, "LIMIT", judge.RESERVE - judge.Decimal(".001")):
                judge.judge(row)
                post.assert_not_called()
            post.return_value.status_code = 200
            post.return_value.json.return_value = dict(
                model=judge.QWEN,
                usage=dict(cost=0.001),
                choices=[
                    dict(
                        message=dict(
                            content=json.dumps(dict.fromkeys(judge.RUBRIC, False))
                        )
                    )
                ],
            )
            judge.judge(row)
            judge.judge(row)
            self.assertEqual(post.call_count, 1)
            self.assertEqual(judge.total(), judge.Decimal(".001"))

    def test_matched_read(self):
        path = judge.OUT / "judge.csv"
        if not path.exists():
            self.skipTest("No complete second read")
        frame = pd.read_csv(judge.OUT / "papers.csv")
        j, q = load(frame.sample(frac=1, random_state=42), path)
        self.assertEqual(q.stratum.value_counts().to_dict(), judge.SIZES)
        self.assertEqual(difference(j, j)["ci95"], [0, 0])
        x = compare(j, q)
        self.assertAlmostEqual(
            x["paired_difference"]["gap_change"], x["qwen"]["gap"] - x["jev"]["gap"]
        )
        self.assertEqual(x["qwen_on_jev_scope"]["eligible"], int((labels(j) > 0).sum()))
        batch, index = packet(j, q)
        self.assertEqual(batch["n"], 48)
        self.assertEqual(len(set(x["paper_id"] for x in index)), 12)
        self.assertEqual(len(set(i["id"] for i in batch["items"])), 48)
        for item in batch["items"]:
            self.assertEqual(item["he"], len(item["ctx"].encode("utf-16-le")) // 2)
            self.assertFalse(set(item) & set(judge.RUBRIC))
        frame.loc[frame.paper_id.eq(q.paper_id.iloc[0]), "text_sha256"] = "bad"
        with self.assertRaises(ValueError):
            load(frame, path)
