"""Offline paired comparison on a new probability subsample of the frozen draw."""

import json
import numpy as np
import pandas as pd
from scipy.stats import t
from alignment_word_judge import OUT, DRAW, SIZES, sample, QWEN, FIELDS, RUBRIC
from alignment_word_precision import joint, paired, labels, Y


def load(frame, path):
    draw = pd.read_csv(DRAW)
    selected = [r["paper_id"] for r in sample(frame.to_dict("records"))]
    q = pd.read_csv(path)
    if (
        selected != draw.paper_id.tolist()
        or not q[FIELDS].equals(draw)
        or not q.model.eq(QWEN).all()
        or not all(q[k].dtype == bool for k in RUBRIC)
    ):
        raise ValueError("Invalid second-model labels, paper order or request identity")
    j = frame.set_index("paper_id").loc[selected].reset_index()
    if not j[FIELDS[:3]].equals(draw[FIELDS[:3]]) or j.model.isna().any():
        raise ValueError("Unmatched Jev texts")
    for df in (j, q):
        df["N_h"] = j.N_h
        df["n_h"] = df.stratum.map(SIZES)
    return j, q


def agreement(x, y):
    # Raw counts for this sample, unweighted. Positive agreement excludes joint negatives.
    a, b, c, d = map(int, [sum(x & y), sum(x & ~y), sum(~x & y), sum(~x & ~y)])
    return dict(
        both_yes=a,
        jev_only=b,
        qwen_only=c,
        both_no=d,
        agreement=(a + d) / len(x),
        positive_agreement=2 * a / (2 * a + b + c) if a + b + c else None,
    )


def readout(df):
    cells = joint(df)
    result = paired(cells)
    counts = np.sum([c for _, c, _ in cells], axis=0)
    result.update(
        eligible=int(counts[1:].sum()),
        parameters=int(counts[2] + counts[4]),
        runtime=int(counts[3] + counts[4]),
        by_stratum={
            h: c.tolist()
            for h, (_, c, _) in zip(("named_phrase", "other_variant"), cells)
        },
    )
    return result


def difference(j, q):
    # Linearize the two domain means together to retain covariance on the same IDs.
    w = j.N_h / j.n_h

    def linearized(df):
        e, p, r = Y[labels(df)].T
        den = w @ e
        gap = w @ (p - r) / den
        return gap, (p - r - gap * e) / den

    a, ua = linearized(j)
    b, ub = linearized(q)
    v = []
    degrees = []
    for _, h in j.groupby("stratum"):
        N = h.N_h.iloc[0]
        n = len(h)
        v.append(N**2 * (1 / n - 1 / N) * np.var((ub - ua)[h.index], ddof=1))
        degrees.append(n - 1)
    if sum(v) == 0:
        return dict(gap_change=b - a, ci95=[b - a, b - a])
    df = sum(v) ** 2 / (np.square(v) / degrees).sum()
    delta = t.ppf(0.975, df) * np.sqrt(sum(v))
    return dict(gap_change=b - a, ci95=[b - a - delta, b - a + delta])


def worst_case(j, q):
    # Signed contribution per frame paper. Minimizing this numerator preserves
    # the sign comparison even when the judges disagree on eligibility.
    def net(df):
        _, w, r = Y[labels(df)].T
        return w - r

    worst = np.minimum(net(j), net(q))
    pop = j.groupby("stratum").N_h.first().sum()
    value = (j.N_h / j.n_h) @ worst / pop
    v = []
    degrees = []
    for _, h in j.groupby("stratum"):
        N = h.N_h.iloc[0]
        n = len(h)
        v.append((N / pop) ** 2 * (1 / n - 1 / N) * np.var(worst[h.index], ddof=1))
        degrees.append(n - 1)
    df = sum(v) ** 2 / (np.square(v) / degrees).sum()
    half = t.ppf(0.975, df) * np.sqrt(sum(v))
    return dict(net_per_word_match=value, ci95=[value - half, value + half])


def compare(j, q):
    ej = labels(j) > 0
    eq = labels(q) > 0
    common = ej & eq
    fixed = q.copy()
    for k in ("behavior_alignment", "authors_claim_alignment"):
        fixed[k] = j[k]
    return dict(
        n=len(j),
        model=QWEN,
        successful_call_cost_usd=q.cost.sum(),
        jev=readout(j),
        qwen=readout(q),
        qwen_on_jev_scope=readout(fixed),
        paired_difference=difference(j, q),
        adverse_label_choice=worst_case(j, q),
        eligibility=agreement(ej, eq),
        all_ratings={k: agreement(j[k] >= 0.5, q[k]) for k in RUBRIC},
        common_scope={
            k: agreement(j.loc[common, k] >= 0.5, q.loc[common, k])
            for k in ("parameter_focus", "runtime_focus")
        },
    )


def comparison_html(d):
    def row(name, a):
        lo, hi = a["gap_ci95"]
        return f'<tr><td>{name}</td><td>{a["eligible"]}</td><td>{a["parameter_share"]:.1%}</td><td>{a["runtime_share"]:.1%}</td><td>{100*a["gap"]:.1f} ({100*lo:.1f} to {100*hi:.1f})</td></tr>'

    e = d["eligibility"]
    w, r = [d["common_scope"][k] for k in ("parameter_focus", "runtime_focus")]
    delta = d["paired_difference"]
    worst = d["adverse_label_choice"]
    a = d["qwen"]
    lo, hi = a["gap_ci95"]
    result = (
        "The second estimate also favors model updates."
        if lo > 0
        else (
            "The second estimate favors runtime supervision."
            if hi < 0
            else "This interval includes equal shares."
        )
    )
    return f"""<p><b>Second model check.</b> On a random {d['n']}-paper subset, Qwen estimated a gap of {a['gap']*100:.1f} points (95% interval {100*lo:.1f} to {100*hi:.1f}). {result} On those same papers Jev estimated {d['jev']['gap']*100:.1f} points. Qwen included {e['qwen_only']} additional papers. The size of the difference depends on the judge.</p>
<details><summary>Where did the two models disagree?</summary>
<p>Qwen3 30B A3B Instruct 2507 saw the title and extracted text, with no Jev scores. The subset includes 48 narrow phrase matches and 112 other matches. Estimates use the original population sizes divided by these new sample sizes. The last row holds Jev’s eligibility decisions fixed and uses Qwen for the two focus questions.</p>
<div class="scroll"><table><thead><tr><th>Judge</th><th>Eligible</th><th>Parameters</th><th>Runtime</th><th>Gap in points (95% interval)</th></tr></thead><tbody>
{row("Jev",d["jev"])}{row("Qwen",a)}{row("Qwen on Jev scope",d["qwen_on_jev_scope"])}</tbody></table></div>
<p>Both included {e['both_yes']} papers, Jev alone included {e['jev_only']}, Qwen alone included {e['qwen_only']} and both excluded {e['both_no']}. Among jointly included papers, positive agreement was {w['positive_agreement']:.0%} for parameter updates and {r['positive_agreement']:.0%} for runtime supervision. This is twice the shared yes count divided by both judges’ total yes votes. These agreement counts and rates describe the subset without weights.</p>
<p>On the matched subset, Qwen’s gap exceeded Jev’s by {delta['gap_change']*100:.1f} points (paired 95% interval {delta['ci95'][0]*100:.1f} to {delta['ci95'][1]*100:.1f}). Even with Jev’s scope fixed, the models disagreed on parameter focus for {w['jev_only']+w['qwen_only']} papers and runtime focus for {r['jev_only']+r['qwen_only']}.</p>
<p><b>What if every disagreement went against the finding?</b> For each paper, choose whichever judge gives the smaller net count for updates minus supervision, scoring excluded papers as zero. Across 100 word matches, including ineligible papers, the estimated net count is {100*worst['net_per_word_match']:.1f} (95% interval {100*worst['ci95'][0]:.1f} to {100*worst['ci95'][1]:.1f}). This exploratory stress test permits parity. It cannot detect errors shared by both judges.</p>
<p>The second read tests sensitivity to the judge. Shared blind spots remain possible. <a href="judge.csv">Download ratings</a> · <a href="comparison.json">Inspect paired estimates</a></p></details>"""


if __name__ == "__main__":
    data = compare(*load(pd.read_csv(OUT / "papers.csv"), OUT / "judge.csv"))
    (OUT / "comparison.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )
    print(data["n"], data["eligibility"], data["qwen"])
