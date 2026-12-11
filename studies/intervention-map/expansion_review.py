"""Blind, reproducible subsample for a human measurement check, including joint negatives."""

import pandas as pd
import numpy as np
from expansion_plan import digest
from alignment_word_review import make_packet, save_packet
from alignment_word_precision import labels

BATCH = "alignment-fresh-v1"


def blind(j, q, out):
    if not j.paper_id.equals(q.paper_id):
        raise ValueError("Pairing error")
    x, y = labels(j), labels(q)
    pool = j.copy()
    pool["category_review"] = np.select(
        [(x == 0) & (y == 0), x.isin([3, 4]) | y.isin([3, 4]), x != y],
        ["both_exclude", "runtime_flag", "other_disagreement"],
        default="other_agreement",
    )
    pool["rank"] = pool.paper_id.map(
        lambda pid: digest((BATCH + ":select:" + pid).encode())
    )
    rows = []
    for key, g in pool.groupby(["stratum", "category_review"]):
        top = g.sort_values("rank").head(3).copy()
        top["review_cell_size"] = len(g)
        top["review_sample_size"] = len(top)
        top["combined_weight"] = (top.N_h / top.n_h) * len(g) / len(top)
        rows.append(top)
    collected = pd.concat(rows)
    order = sorted(
        collected.paper_id, key=lambda pid: digest((BATCH + ":order:" + pid).encode())
    )
    batch, index = make_packet(j, order, BATCH, require_version=False)
    save_packet(batch, index, out)
    collected[
        [
            "paper_id",
            "stratum",
            "category_review",
            "review_cell_size",
            "review_sample_size",
            "combined_weight",
        ]
    ].to_csv(out / "review-design.csv", index=False)
    if not np.isclose(
        collected.combined_weight.sum(), j.groupby("stratum").N_h.first().sum()
    ):
        raise ValueError("Audit weighting error")
