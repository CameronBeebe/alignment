"""Exploratory robustness checks using the released paired CSV and sampling frame."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results/alignment-word-expansion"
DRAW = ROOT / "data/alignment-word-expansion/draw.csv"


def signed(frame, judge):
    eligible = frame[judge + "_behavior_alignment"].ge(0.5) & frame[
        judge + "_authors_claim_alignment"
    ].ge(0.5)
    updates = frame[judge + "_parameter_focus"].ge(0.5)
    runtime = frame[judge + "_runtime_focus"].ge(0.5)
    contribution = eligible * (updates.astype(int) - runtime.astype(int))
    return eligible, contribution


def leave_one_out(frame, judge):
    """Keep the original design weights while excluding one domain at a time."""
    eligible, y = signed(frame, judge)
    w = frame.N_h / frame.n_h
    result = {}
    for key in ["category", "year"]:
        result[key] = {}
        for value in sorted(frame[key].unique()):
            retain = frame[key].ne(value)
            result[key][value] = float(w.dot(y * retain) / w.dot(eligible * retain))
    return result


def signed_interval(y, population):
    """Single-stratum mean over all matches, including zero contributions."""
    n = len(y)
    mean = float(np.mean(y))
    se = float(np.sqrt((1 / n - 1 / population) * np.var(y, ddof=1)))
    half_width = t.ppf(0.975, n - 1) * se
    return dict(
        sample=n,
        updates_only=int((y == 1).sum()),
        runtime_only=int((y == -1).sum()),
        signed_mean=mean,
        ci95=[float(mean - half_width), float(mean + half_width)],
    )


def reversal_check(y, population):
    """Hold eligibility fixed and turn update-only papers into runtime-only papers."""
    low, high = signed_interval(y, population)["ci95"]
    if low <= 0 <= high:
        return 0
    changed = y.copy()
    for count, idx in enumerate(np.flatnonzero(y == 1), 1):
        changed[idx] = -1
        low, high = signed_interval(changed, population)["ci95"]
        if low <= 0 <= high:
            return count
    return None


def analyze(source=OUT):
    draw = pd.read_csv(DRAW)
    ratings = pd.read_csv(source / "study.csv")
    df = ratings.merge(
        draw[["paper_id", "month", "category", "stratum", "N_h", "n_h"]],
        on=["paper_id", "stratum", "N_h", "n_h"],
        validate="one_to_one",
    )
    if len(df) != len(draw) or len(df) != len(ratings) or len(df) != 1571:
        raise ValueError("Incomplete paired sample")
    df["year"] = df.month.str[:4]
    broad = df[df.stratum == "other_variant"]
    n_pop = int(broad.N_h.iloc[0])
    jev, qwen = [signed(broad, name)[1].to_numpy() for name in ("jev", "qwen")]
    return dict(
        broad_only=dict(
            lower_judgment_per_paper=signed_interval(np.minimum(jev, qwen), n_pop),
            reversals_to_include_zero=reversal_check(jev, n_pop),
            observed_jev_update_only_qwen_runtime_only=int(((jev == 1) & (qwen == -1)).sum()),
        ),
        combined_gap_after_excluding_group={
            name: leave_one_out(df, name) for name in ("jev", "qwen")
        },
    )


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2, allow_nan=False))
