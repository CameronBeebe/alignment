"""Offline diagnostics for a finished collection, including missing-paper bounds.

No requests are made. Each cached paper must match the exact frozen request.
The all-paper summary is produced only by alignment_word_confirm.py.
"""

import json

import pandas as pd

from alignment_word_audit import DRAW
from alignment_word_collect import CURRENT, METHODS, score
from alignment_word_confirm import WORK, validate
from alignment_word_results import share
from estimate import ratio_stats
from fulltext_sources import WORD_DRAW_WITHDRAWALS as WITHDRAWN


def diagnostic(frame, available, scope=0.5, focus=0.5):
    eligible = (
        available
        & frame.behavior_alignment.ge(scope)
        & frame.authors_claim_alignment.ge(scope)
    )
    w = frame.parameter_focus.ge(focus)
    r = frame.runtime_focus.ge(focus)
    result = dict(
        available=int(available.sum()),
        eligible=int(eligible.sum()),
        by_stratum=eligible.groupby(frame.stratum).sum().to_dict(),
        ratio=ratio_stats(frame, eligible & w, eligible & r),
        shares={
            k: share(frame, eligible, v)
            for k, v in {
                "parameters": w,
                "runtime": r,
                "parameters_only": w & ~r,
                "runtime_only": r & ~w,
                "both": w & r,
                "neither": ~w & ~r,
            }.items()
        },
    )
    graded = []
    for key in METHODS:
        # Avoid floating-point artifacts for probabilities such as 0.18 + 0.32.
        studied = (frame[key + "_p3"] + frame[key + "_p4"]).round(10).ge(0.5)
        graded.append(eligible & studied)
        result[key] = share(frame, eligible, studied)
    result["graded_ratio"] = ratio_stats(frame, *graded)
    if {"weights", "supervision", "scaffolding"} <= set(frame.columns):
        result["any_intervention"] = ratio_stats(
            frame,
            eligible & frame.weights.ge(0.5),
            eligible & frame[["supervision", "scaffolding"]].max(axis=1).ge(0.5),
        )
    return result


def inspect(frame):
    present = frame.model.notna()
    primary = diagnostic(frame, present)
    w, r = (primary["ratio"][key] for key in ("W", "E"))
    missing = frame.loc[~present]
    weight = float((missing.N_h / missing.n_h).sum())
    result = {
        "observed_domain": primary,
        "missing": missing.paper_id.tolist(),
        "missing_weight": weight,
        "ratio_bounds_if_all_missing_are_eligible": [
            w / (r + weight) if r + weight else None,
            (w + weight) / r if r else None,
        ],
        "excluding_known_withdrawals": diagnostic(
            frame, present & ~frame.paper_id.isin(WITHDRAWN)
        ),
        "scope_threshold": {
            str(t): diagnostic(frame, present, scope=t)["ratio"] for t in (0.3, 0.7)
        },
        "focus_threshold": {
            str(t): diagnostic(frame, present, focus=t)["ratio"] for t in (0.3, 0.7)
        },
    }
    pilot = pd.read_csv(DRAW)
    fresh = frame.loc[~frame.paper_id.isin(pilot.paper_id)].copy()
    fresh["n_h"] = fresh.groupby("stratum").paper_id.transform("size")
    fresh["N_h"] -= fresh.stratum.map(pilot.groupby("stratum").size())
    result["excluding_pilot"] = diagnostic(fresh, fresh.model.notna())
    if "language_model_focus" in frame:
        result["language_models"] = diagnostic(
            frame, present & frame.language_model_focus.ge(0.5)
        )
        for name, mask in frame.groupby("stratum").groups.items():
            part = frame.loc[mask]
            result[name] = diagnostic(part, part.model.notna())
    if weight:
        scope = (
            present
            & frame.behavior_alignment.ge(0.5)
            & frame.authors_claim_alignment.ge(0.5)
        )
        a, b = scope & frame.parameter_focus.ge(0.5), scope & frame.runtime_focus.ge(
            0.5
        )
        result["all_missing_runtime_only"] = ratio_stats(frame, a, b | ~present)
        result["all_missing_parameter_only"] = ratio_stats(frame, a | ~present, b)
    return result


def run(work):
    df, verified = validate(work)
    cache = work / "jev"
    ids = {json.loads(p.read_text())["paper_id"] for p in cache.glob("*.json")}
    if not ids or not ids.issubset(verified):
        raise ValueError("Missing verified sources for cache")
    rows = [
        score(row, work / "texts", cache, offline=True)
        for row in df.itertuples()
        if row.paper_id in ids
    ]
    scores = pd.DataFrame(rows)
    for k in CURRENT.keys() - METHODS.keys():
        if not scores[k].between(0, 1).all():
            raise ValueError(k)
    for k in METHODS:
        probs = scores[[f"{k}_p{i}" for i in range(5)]]
        if (
            not (probs.ge(0) & probs.le(1)).all().all()
            or not (probs.sum(axis=1) - 1).abs().le(0.026).all()
        ):
            raise ValueError(k)
    frame = df.merge(scores, on="paper_id", how="left", validate="one_to_one")
    out = inspect(frame)
    out.update(
        pages=int(scores.pages.sum()),
        short_pages=int(scores.pages_under_40_chars.sum()),
        long_context=int(scores.long_context.sum()),
        draw_size=len(frame),
    )
    folder = work / "checks"
    folder.mkdir(exist_ok=True)
    scores.to_csv(folder / "verified_scores.csv", index=False)
    target = folder / "sensitivity.json"
    target.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    print(target, len(scores), "verified responses for", len(df), "sampled papers")


if __name__ == "__main__":
    run(WORK)
