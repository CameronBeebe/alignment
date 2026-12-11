"""Diagnose how each eligible paper affects the revised focus estimate."""

import pandas as pd

from alignment_word_audit import DRAW
from alignment_word_focus import OUT
from alignment_word_results import read_draw


def influence(draw, scores):
    data = read_draw(draw, scores)
    selected = data.behavior_alignment.ge(0.5) & data.authors_claim_alignment.ge(0.5)
    df = data.loc[selected].copy()
    df["sampling_weight"] = df.N_h / df.n_h
    weights = df.sampling_weight * df.parameter_focus.ge(0.5)
    runtime = df.sampling_weight * df.runtime_focus.ge(0.5)
    df["fraction_of_weight_total"] = weights / weights.sum()
    df["fraction_of_runtime_total"] = runtime / runtime.sum()
    # A changed scope label holds the sampling design and all other labels fixed.
    remaining = runtime.sum() - runtime
    df["ratio_if_out_of_scope"] = (weights.sum() - weights) / remaining.where(
        remaining > 0
    )
    columns = [
        "paper_id",
        "stratum",
        "sampling_weight",
        "behavior_alignment",
        "authors_claim_alignment",
        "parameter_focus",
        "runtime_focus",
        "fraction_of_weight_total",
        "fraction_of_runtime_total",
        "ratio_if_out_of_scope",
        "title",
    ]
    return df[columns].sort_values(
        ["sampling_weight", "paper_id"], ascending=[False, True]
    )


if __name__ == "__main__":
    influence(DRAW, OUT).to_csv(
        OUT.with_name("alignment_word_pilot_influence.csv"), index=False
    )
