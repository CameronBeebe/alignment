"""Estimate full-paper focus using the original word-audit sampling weights."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t
from scipy.special import expit, logit

from alignment_word_audit import DRAW
from alignment_word_collect import METHODS, REPLACEMENTS, SCORES
from estimate import ratio_stats, total, variance
from alignment_word_focus import OUT as FOCUS


def share(df, selected, positive):
    denominator = total(df, selected)
    p = total(df, selected & positive) / denominator if denominator else None
    ci = None
    if p is not None and 0 < p < 1:
        linear = (
            np.asarray(selected & positive, dtype=float) - p * selected
        ) / denominator
        v, dfree = variance(df, linear)
        delta = t.ppf(0.975, dfree) * math.sqrt(v) / (p * (1 - p))
        ci = expit(logit(p) + np.array([-delta, delta])).tolist()
    return dict(count=int((selected & positive).sum()), share=p, ci95=ci)


def summarize(df, cutoff, focus_cutoff=0.5):
    relevant = df.alignment_relevance.ge(cutoff)
    framed = df.alignment_framing.ge(cutoff)
    w, e = df.weights_primary.ge(focus_cutoff), df.external_primary.ge(focus_cutoff)
    results = {}
    for key, selected in {
        "all_word_matches": pd.Series(True, index=df.index),
        "substantive_alignment": relevant,
        "substantive_and_self_framed": relevant & framed,
    }.items():
        results[key] = dict(
            sampled=int(selected.sum()),
            estimated_papers=total(df, selected),
            positive_by_stratum=selected.groupby(df.stratum).sum().to_dict(),
            focus={
                k: share(df, selected, v)
                for k, v in {
                    "weights": w,
                    "runtime": e,
                    "weight_only": w & ~e,
                    "runtime_only": e & ~w,
                    "both": w & e,
                    "neither": ~w & ~e,
                }.items()
            },
            weight_to_runtime=ratio_stats(df, selected & w, selected & e),
            # Secondary measure: presence of the mechanism anywhere in the contribution.
            intervention_ratio=ratio_stats(
                df,
                selected & df.weights.ge(0.5),
                selected & df[["supervision", "scaffolding"]].max(axis=1).ge(0.5),
            ),
        )
    return results


def read_draw(draw, scores):
    df = pd.read_csv(draw).merge(
        pd.read_csv(scores),
        on="paper_id",
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    if (
        not df._merge.eq("both").all()
        or not (df.groupby("stratum").size() == df.groupby("stratum").n_h.first()).all()
    ):
        raise ValueError("Incomplete stratified sample")
    return df


def current_summary(draw, scores, exclude_pilot=False):
    df = read_draw(draw, scores)
    if exclude_pilot:
        # Conditional on the realized overlap, the remaining draws are SRSs
        # from each stratum minus the entire frozen pilot frame of 32 IDs.
        pilot = pd.read_csv(DRAW)
        df = df.loc[~df.paper_id.isin(pilot.paper_id)].copy()
        df["N_h"] -= df.stratum.map(pilot.groupby("stratum").size())
        df["n_h"] = df.groupby("stratum").paper_id.transform("size")
    for key in (*REPLACEMENTS.values(), "weights", "supervision", "scaffolding"):
        if not df[key].between(0, 1).all():
            raise ValueError(f"Missing or invalid {key}")
    frame = df.rename(columns={new: old for old, new in REPLACEMENTS.items()})
    out = summarize(frame, 0.5)
    eligible = df.behavior_alignment.ge(0.5) & df.authors_claim_alignment.ge(0.5)
    # Levels 3 and 4 mean the authors investigated the method themselves.
    # An equal split is counted positive, matching the binary focus cutoff.
    for key in METHODS:
        cols = df[[f"{key}_p{i}" for i in range(5)]]
        if (
            not (cols.ge(0) & cols.le(1)).all().all()
            or not (cols.sum(axis=1) - 1).abs().le(0.026).all()
        ):
            raise ValueError(f"Invalid level probabilities for {key}")
        studied = cols.iloc[:, 3:].sum(axis=1).ge(0.5)
        out["substantive_and_self_framed"].setdefault("graded_cross_check", {})[key] = (
            share(df, eligible, studied)
        )
    return out


def main():
    df = read_draw(DRAW, SCORES)
    for col in [
        "weights_primary",
        "external_primary",
        "alignment_relevance",
        "alignment_framing",
    ]:
        if not df[col].between(0, 1).all():
            raise ValueError(f"Missing or invalid {col} score")
    out = dict(
        papers=len(df),
        pages=int(df.pages.sum()),
        population=int(df.groupby("stratum").N_h.first().sum()),
        by_scope_threshold={str(c): summarize(df, c) for c in [0.3, 0.5, 0.7]},
        by_focus_threshold={
            str(c): summarize(df, 0.5, c)["substantive_and_self_framed"][
                "weight_to_runtime"
            ]
            for c in (0.3, 0.5, 0.7)
        },
    )
    check = (
        pd.read_csv(FOCUS).set_index("paper_id").reindex(df.paper_id).set_axis(df.index)
    )
    for k in (
        "authors_claim_alignment",
        "behavior_alignment",
        "parameter_focus",
        "runtime_focus",
    ):
        if not check[k].between(0, 1).all():
            raise ValueError(f"Incomplete paired rubric: {k}")
    if not df.text_sha256.eq(check.text_sha256).all() or len(pd.read_csv(FOCUS)) != len(
        df
    ):
        raise ValueError("Rubrics must cover exactly the same texts")
    alternate = df.assign(
        weights_primary=check.parameter_focus, external_primary=check.runtime_focus
    )
    out["alternative_focus_original_scope"] = summarize(alternate, 0.5)[
        "substantive_and_self_framed"
    ]
    alternate = alternate.assign(
        alignment_relevance=check.behavior_alignment,
        alignment_framing=check.authors_claim_alignment,
    )
    out["alternative_focus_and_scope"] = summarize(alternate, 0.5)
    out["alternative_scope_sensitivity"] = {
        str(c): summarize(alternate, c)["substantive_and_self_framed"][
            "weight_to_runtime"
        ]
        for c in (0.3, 0.5, 0.7)
    }
    with SCORES.with_name("alignment_word_audit.json").open("w") as f:
        json.dump(out, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-scores", type=Path)
    parser.add_argument("--draw", type=Path, default=DRAW)
    args = parser.parse_args()
    if args.current_scores:
        print(
            json.dumps(
                current_summary(args.draw, args.current_scores),
                indent=2,
                allow_nan=False,
            )
        )
    elif args.draw != DRAW:
        parser.error("--draw requires --current-scores")
    else:
        main()
