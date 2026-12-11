"""Reproduce the fixed fresh-sample test and the matched, two-stratum analyses offline."""

import argparse, json, re
from pathlib import Path
from decimal import Decimal
import pandas as pd
import numpy as np
from scipy.stats import binomtest
from expansion_plan import (
    WORK,
    OUT,
    verify,
    audit,
    digest,
    signature,
    MODEL,
    CURRENT,
    CORE,
)
from expansion_score import response_path, body_for, Ledger, TEXT, CEILING, JEV_PRICE
from alignment_word_precision import labels, joint, bootstrap, Y
from alignment_word_compare import compare, readout
from alignment_word_results import share
from fulltext_sources import local_name
from alignment_word_collect import METHODS
from estimate import ratio_stats

# Verify withdrawals from arXiv submission histories and preserve the original IDs.
WITHDRAWN = {
    "arxiv:2602.07608",
    "arxiv:2512.17951",
    "arxiv:2501.11218",
    "arxiv:2509.00091",
    "arxiv:2502.09815",
    "arxiv:2312.08926",
}


def write_json(path, d):
    path.write_text(json.dumps(d, indent=2, allow_nan=False, ensure_ascii=False) + "\n")


def collect_verified(dest):
    rows = verify()
    audit.WORK = WORK
    out = {"jev": [], "qwen": []}
    ledger = Ledger()
    core = {
        r["paper_id"]
        for h, n in CORE.items()
        for r in [x for x in rows if x["stratum"] == h][:n]
    }
    for r in rows:
        pid = r["paper_id"]
        text = TEXT / (local_name(pid) + ".txt")
        meta = json.loads(text.with_suffix(".json").read_text())
        data = text.read_bytes()
        if (
            digest(data) != meta["text_sha256"]
            or meta["paper_id"] != pid
            or data.count(b"[Page ") < meta["pages"]
        ):
            raise ValueError("Source mismatch " + pid)
        edition = re.search(
            r"arxiv\s*:\s*" + re.escape(pid[6:]) + r"(v\d+)\b", data.decode(), re.I
        )
        version = (
            edition[1].lower() if edition else (meta["url"].split(pid[6:])[-1] or "")
        )
        for k in out:
            p = response_path(r, k)
            if k == "qwen" and not p.exists() and pid not in core:
                continue
            rec = json.loads(p.read_text())
            req = body_for(r, k, meta)
            if (
                rec["model"] != req["model"]
                or rec["paper_id"] != pid
                or rec["request_sha256"] != signature(req)
                or rec["content_sha256"] != meta["text_sha256"]
            ):
                raise ValueError("Request mismatch " + pid)
            usage = rec["usage"]
            cost = Decimal(rec["cost"])
            if (k == "jev" and cost != usage["input_tokens"] * JEV_PRICE) or (
                k == "qwen" and cost != Decimal(str(usage["cost"]))
            ):
                raise ValueError("Billing mismatch")
            detail = dict(
                paper_id=pid,
                stratum=r["stratum"],
                text_sha256=meta["text_sha256"],
                request_sha256=rec["request_sha256"],
                model=rec["model"],
                provider=rec.get("provider"),
                cost=rec["cost"],
                input_tokens=usage["input_tokens" if k == "jev" else "prompt_tokens"],
                output_tokens=usage[
                    "output_tokens" if k == "jev" else "completion_tokens"
                ],
            )
            if k == "jev":
                detail = {
                    **r,
                    **{
                        x: meta[x]
                        for x in (
                            "pages",
                            "pages_under_40_chars",
                            "pdf_sha256",
                            "url",
                            "verification",
                        )
                    },
                    "normalization": meta.get("normalization", ""),
                    "raw_text_sha256": meta.get("raw_text_sha256", meta["text_sha256"]),
                    "known_withdrawal": pid in WITHDRAWN,
                    "versioned_pdf_url": "https://arxiv.org/pdf/" + pid[6:] + version,
                    **detail,
                }
            out[k].append({**detail, **rec["scores"]})
    first = WORK / "before-layout-repair/jev.json"
    if first.exists():
        original = json.loads(first.read_text())
        primary = next(d for d in out["jev"] if d["paper_id"] == original["paper_id"])
        if original["content_sha256"] != primary["raw_text_sha256"]:
            raise ValueError("Unmatched original padding record")
        write_json(
            dest / "padding-check.json",
            dict(
                paper_id=original["paper_id"],
                before_text=original["content_sha256"],
                after_text=primary["text_sha256"],
                original_request=original["request_sha256"],
                original_cost=original["cost"],
                before={k: original["scores"][k] for k in audit.RUBRIC},
                after={k: primary[k] for k in audit.RUBRIC},
            ),
        )
    for k in out:
        if ledger.amount[k] > CEILING[k]:
            raise ValueError("Excess reservations")
        values = out[k]
        if len(values) != len(rows):
            values = [r for r in values if r["paper_id"] in core]
            if k != "qwen" or len(values) != len(core):
                raise ValueError("Incomplete cohort")
        pd.DataFrame(values).to_csv(
            dest / ("papers.csv" if k == "jev" else "judge.csv"), index=False
        )
    write_json(
        dest / "billing.json",
        {
            k: dict(
                reported_usd=float(
                    sum(
                        Decimal(json.loads(p.read_text())["cost"])
                        for p in (ledger.root / k).glob("*.json")
                        if json.loads(p.read_text())["state"] == "reported"
                    )
                ),
                including_reserves_usd=float(ledger.amount[k]),
                cap_usd=float(CEILING[k]),
                attempts=sum(
                    n for (model, pid), n in ledger.count.items() if k == model
                ),
            )
            for k in out
        },
    )


def load_tables(dest):
    original = pd.DataFrame(verify())
    j = pd.read_csv(dest / "papers.csv", float_precision="round_trip")
    q = pd.read_csv(dest / "judge.csv", float_precision="round_trip")
    if (
        not j[original.columns].astype(str).equals(original)
        or not j.model.eq(MODEL).all()
    ):
        raise ValueError("Original Jev draw or model mismatch")
    if (
        not j[list(CURRENT.keys() - METHODS.keys())]
        .apply(lambda x: x.between(0, 1))
        .all()
        .all()
    ):
        raise ValueError("Invalid Jev probabilities")
    for k in METHODS:
        probs = j[[k + "_p" + str(i) for i in range(5)]]
        if probs.isna().any().any() or (probs.sum(axis=1) - 1).abs().max() > 0.026:
            raise ValueError("Invalid graded scores")
    if len(q) == len(j):
        matched = j.copy()
    else:
        matched = pd.concat(
            [j.query("stratum==@h").head(n) for h, n in CORE.items()], ignore_index=True
        )
    for k in ["paper_id", "stratum", "text_sha256"]:
        if not matched[k].equals(q[k]):
            raise ValueError("Mismatched second judge")
    if not q.model.eq(audit.QWEN).all() or not all(q[k].dtype == bool for k in audit.RUBRIC):
        raise ValueError("Qwen instrument mismatch")
    q["N_h"] = matched.N_h
    q["n_h"] = matched["n_h"] = matched.groupby("stratum").paper_id.transform("size")
    return j, matched, q


def stratum(df):
    code = labels(df)
    N = int(df.N_h.iloc[0])
    n = len(df)
    counts = np.bincount(code, minlength=5)
    if df.N_h.nunique() != 1 or not df.n_h.eq(n).all():
        raise ValueError("Bad stratum")
    # In a single stratum the paired statistic is a one-sample test on {-1,0,1}.
    eligible = code > 0
    p = eligible & df.parameter_focus.ge(0.5)
    r = eligible & df.runtime_focus.ge(0.5)
    stats = ratio_stats(df, p, r)
    from scipy.stats import t

    raw = p.to_numpy(dtype=float) - r.to_numpy(dtype=float)
    gap = raw.sum() / eligible.sum()
    resid = raw - gap * eligible.to_numpy(dtype=float)
    se = np.sqrt((1 / n - 1 / N) * resid.var(ddof=1)) / eligible.mean()
    delta = t.ppf(0.975, n - 1) * se
    return dict(
        sample=n,
        eligible=int(eligible.sum()),
        population=N,
        counts=counts.tolist(),
        parameter_share=float(p.sum() / eligible.sum()),
        runtime_share=float(r.sum() / eligible.sum()),
        gap=float(gap),
        gap_ci95=[gap - delta, gap + delta],
        ratio=stats["ratio"],
        ratio_ci95=stats["ci95"],
        p_two_sided=stats["equality"]["p_two_sided"],
        conditional_binomial_p=binomtest(
            int(counts[2]), int(counts[2] + counts[3])
        ).pvalue,
    )


def efficiency(j, q):
    # Compare at the same per-judge n_h. A disjoint SRS has covariance -S_jq/N_h.
    def residual(df):
        w = df.N_h / df.n_h
        e, p, r = Y[labels(df)].T
        den = w @ e
        return (p - r - e * (w @ (p - r) / den)) / den

    a, b = residual(j), residual(q)
    paired_var = disjoint_var = 0.0
    for h, group in j.groupby("stratum"):
        n = len(group)
        N = int(group.N_h.iloc[0])
        if n * 2 > N:
            raise ValueError("Impossible disjoint allocation")
        c = np.cov(a[group.index], b[group.index], ddof=1)
        paired_var += N**2 * (1 / n - 1 / N) * (np.trace(c) - 2 * c[0, 1])
        disjoint_var += N**2 * ((1 / n - 1 / N) * np.trace(c) + 2 * c[0, 1] / N)
    return dict(
        paired_se=float(np.sqrt(paired_var)),
        disjoint_se=float(np.sqrt(disjoint_var)),
        estimated_variance_reduction=float(1 - paired_var / disjoint_var),
    )


def summary(df):
    e = labels(df) > 0
    ans = readout(df)
    ans.update(
        sample=len(df),
        bootstrap=bootstrap(joint(df), 100000),
        estimated_eligible=float((df.N_h / df.n_h) @ e),
        strata={k: stratum(g) for k, g in df.groupby("stratum")},
        components={
            key: share(df, e, labels(df) == n)
            for n, key in enumerate(
                ["excluded", "neither", "parameters_only", "runtime_only", "both"]
            )
            if n
        },
    )
    return ans


def analysis(j, m, q):
    result = compare(m, q)
    e = (labels(m) > 0) & (labels(q) > 0)
    common = []
    for df in (m, q):
        fixed = df.copy()
        fixed["behavior_alignment"] = fixed["authors_claim_alignment"] = e
        common.append(readout(fixed))
    sig = labels(j) > 0
    excluded = {}
    for name, papers in [("jev", j), ("qwen", q)]:
        check = papers.copy()
        check.loc[check.paper_id.isin(WITHDRAWN), "model"] = None
        excluded[name] = readout(check)
    a = summary(j)
    b = summary(q)
    result.update(
        fixed_both_eligible=dict(jev=common[0], qwen=common[1]),
        pairing=efficiency(m, q),
    )
    return dict(
        primary_holdout=a["strata"]["other_variant"],
        known_withdrawals=sorted(WITHDRAWN),
        without_known_withdrawals=excluded,
        jev=a,
        qwen=b,
        matched=result,
        pages=int(j.pages.sum()),
        short_pages=int(j.pages_under_40_chars.sum()),
        word_matches=int(j.groupby("stratum").N_h.first().sum()),
        alternative_jev=dict(
            any_use=ratio_stats(
                j,
                sig & j.weights.ge(0.5),
                sig & j[["supervision", "scaffolding"]].max(axis=1).ge(0.5),
            ),
            thresholds={
                f"scope_{s}_focus_{f}": ratio_stats(
                    j,
                    (j.behavior_alignment.ge(s) & j.authors_claim_alignment.ge(s))
                    & j.parameter_focus.ge(f),
                    (j.behavior_alignment.ge(s) & j.authors_claim_alignment.ge(s))
                    & j.runtime_focus.ge(f),
                )
                for s, f in [(0.3, 0.5), (0.7, 0.5), (0.5, 0.3), (0.5, 0.7)]
            },
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-cache", action="store_true")
    parser.add_argument("--source", type=Path, default=OUT)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.verify_cache:
        collect_verified(args.source)
    j, m, q = load_tables(args.source)
    result = analysis(j, m, q)
    write_json(args.out / "estimates.json", result)
    print(result["primary_holdout"])
    print("Matched n", len(m), "unique papers", len(j))


if __name__ == "__main__":
    main()
