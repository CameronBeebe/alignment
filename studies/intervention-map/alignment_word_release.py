"""Render an offline, explicitly coverage-labelled report from verified scores."""

import json
import math
from html import escape
from pathlib import Path

import pandas as pd

from alignment_word_checks import inspect
from alignment_word_precision import quality
from alignment_word_confirm import FROZEN, WORK
from fulltext_sources import WORD_DRAW_WITHDRAWALS, digest
from semantic_map import ROOT

OUT = ROOT / "results/alignment-word-confirmatory"


def ci(entry):
    return "–".join(f"{v:.2f}" for v in entry["ci95"])


def report(stats, frame, second=""):
    a = stats["observed_domain"]
    q = a["shares"]
    ratio = a["ratio"]
    count = a["available"]
    missing = stats["missing"]
    status = "Interim results" if missing else "Complete draw"
    precision = stats["precision"]
    low, high = precision["gap_ci95"]
    resample = precision["bootstrap"]
    tested = precision["contrast_p_two_sided"]

    def bar(label, key):
        data = q[key]
        lower, upper = data["ci95"]
        value = data["share"]
        return f'<div class="bar {key}"><div class="barlabel"><b>{label}</b><b>{value:.1%}</b></div><div class="track"><div style="width:{value:.3%}"></div><i style="left:{lower:.3%};width:{upper-lower:.3%}"></i><b style="left:{value:.3%}"></b></div><div class="range">95% interval &nbsp; {lower:.1%}–{upper:.1%}</div></div>'

    rows = [
        ("Central research focus", ratio),
        ("Graded investigation", a["graded_ratio"]),
        ("Any substantive intervention", a["any_intervention"]),
        ("Language models only", stats["language_models"]["ratio"]),
        ("Excluding pilot overlap", stats["excluding_pilot"]["ratio"]),
        ("Excluding known withdrawals", stats["excluding_known_withdrawals"]["ratio"]),
    ]
    x = lambda v: 100 * (math.log2(v) + 1) / 5

    def chart_row(label, entry):
        low, high = entry["ci95"]
        v = entry["ratio"]
        return f'<div class="line"><span>{label}</span><div class="axis"><i style="left:{x(low):.3f}%;width:{x(high)-x(low):.3f}%"></i><b style="left:{x(v):.3f}%"></b></div><span><strong>{v:.2f}</strong> &nbsp; {ci(entry)}</span></div>'

    def share_row(label, entry):
        bounds = "–".join(f"{v:.1%}" for v in entry["ci95"])
        return f'<tr><td>{label}</td><td>{entry["count"]}</td><td>{entry["share"]:.1%}</td><td>{bounds}</td></tr>'

    breakdown = "".join(
        share_row(label, q[key])
        for label, key in [
            ("Parameters only", "parameters_only"),
            ("Runtime only", "runtime_only"),
            ("Both", "both"),
            ("Neither", "neither"),
        ]
    )
    detail = ""
    for key, label, N in [
        ("named_phrase", "Narrow phrases", 4133),
        ("other_variant", "Other variants", 43298),
    ]:
        d = stats[key]
        detail += f'<tr><td>{label}</td><td>{N:,}</td><td>{d["available"]}/256</td><td>{d["eligible"]}</td><td>{d["ratio"]["ratio"]:.2f}</td></tr>'
    pending = ""
    if missing:
        lo, hi = stats["ratio_bounds_if_all_missing_are_eligible"]
        links = " · ".join(
            f'<a href="https://arxiv.org/abs/{k[6:]}">{k[6:]}</a>' for k in missing
        )
        pending = f"""<h3>How far could the missing papers move the estimate?</h3>
<p>The remaining {len(missing)} papers have no scores here. Assigning them all to eligible runtime-only work yields <b>{lo:.2f}</b>. Assigning them all to eligible parameter-only work yields <b>{hi:.2f}</b>. These are extremes for the point estimate with the other labels fixed. Across all {precision["completion_sensitivity"]["joint_count_patterns"]:,} possible joint count patterns for the missing papers, the smallest lower endpoint of the 95% sampling interval was {precision["completion_sensitivity"]["min_lower_endpoint"]:.2f}. This check holds the existing Jev labels fixed.</p>
<p class="note">Unscored papers &nbsp; {links}</p>"""
    grade = a["parameter_centrality"]["share"], a["runtime_centrality"]["share"]
    evidence = []
    for r in frame.itertuples():
        if pd.isna(r.model):
            group = "Unscored"
        elif min(r.behavior_alignment, r.authors_claim_alignment) < 0.5:
            group = "Outside scope"
        elif r.parameter_focus >= 0.5:
            group = "Both" if r.runtime_focus >= 0.5 else "Parameters"
        else:
            group = "Runtime" if r.runtime_focus >= 0.5 else "Neither"
        scores = [
            r.behavior_alignment,
            r.authors_claim_alignment,
            r.parameter_focus,
            r.runtime_focus,
        ]
        cells = "".join(
            "<td>—</td>" if pd.isna(v) else f"<td>{v:.2f}</td>" for v in scores
        )
        evidence.append(
            f'<tr data-label="{group}"><td><a href="https://arxiv.org/abs/{r.paper_id[6:]}">{escape(r.title)}</a><small>{r.paper_id[6:]} · {group}</small></td>{cells}</tr>'
        )
    threshold = stats["focus_threshold"]
    active = (
        frame.model.notna()
        & frame.behavior_alignment.ge(0.5)
        & frame.authors_claim_alignment.ge(0.5)
    )
    borderline = frame.loc[
        active & frame.stratum.eq("other_variant") & frame.runtime_focus.ge(0.5)
    ]
    close = int(borderline.authors_claim_alignment.between(0.5, 0.55).sum())
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Where alignment papers intervene</title>
<style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:900px;padding:38px 5% 84px;color:#193336;background:#faf9f4;font:16px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}}
h1,h2,h3{{font:normal 32px/1.12 Georgia,serif;letter-spacing:-.025em;margin:30px 0 10px}} h1{{font-size:clamp(38px,6vw,62px);margin-top:15px}}h3{{font-size:25px}}
header{{border-top:4px solid #15645b;padding-top:14px}}.kicker,small,.note{{font-size:13px;color:#4c6261}}small{{display:block;margin-top:4px}}.kicker{{text-transform:uppercase;letter-spacing:.09em;font-weight:650}}
.lead{{font-size:20px}}a,strong{{color:#006456}}a{{text-underline-offset:3px}}figure{{margin:22px 0;background:#eaf1eb;padding:15px 18px}}
.line{{display:grid;grid-template-columns:35% 1fr 23%;gap:12px;align-items:center;font-size:14px}}.line span:last-child{{text-align:right;white-space:nowrap}}.axis{{height:40px;position:relative;background:linear-gradient(to right,transparent calc(20% - 1px),#899e97 calc(20% - 1px) 20%,transparent 20%)}}
.axis i,.axis b{{position:absolute;top:50%;background:#006456}}.axis i{{height:3px;margin-top:-1px}}.axis b{{width:11px;height:11px;border-radius:100%;transform:translate(-50%,-50%)}}.axis em{{position:absolute;transform:translateX(-50%);font:12px system-ui;color:#4c6261}}
.scale .axis{{height:22px;background:none}}.scale{{font-size:12px;color:#4c6261}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:9px 7px;text-align:right;border-bottom:1px solid #cddbd4}}td:first-child,th:first-child{{text-align:left}}th{{font-weight:600}}tr:hover{{background:#edf3ec}}select,input{{font:inherit;padding:7px;border:1px solid #97aaa1;background:#fff;max-width:100%;margin:4px 5px 8px 0}}summary{{font-weight:bold;cursor:pointer;color:#006456}}details{{padding-top:18px;border-top:1px solid #acbdb8;margin-top:24px}}#list td:first-child{{min-width:240px}}
@media(max-width:740px){{.line{{grid-template-columns:1fr auto;gap:0 6px;font-size:13px}}.axis{{grid-row:2;grid-column:1/-1;height:24px}}figure{{padding:12px}}.scale .axis{{margin-top:6px}}}}
@media print{{body{{padding:8px;font-size:12px}}details{{display:none}}figure,table{{break-inside:avoid}}}}.barlabel,.scale100{{display:flex;justify-content:space-between;align-items:baseline;gap:12px}}.barlabel b:last-child{{font-size:23px}}.bar{{color:#095b54}}.runtime{{color:#8f4025}}.range{{text-align:right;font-size:12px;color:#425955;margin:6px 0 12px}}.track{{position:relative;background:#d4dfd9;height:16px;margin-top:3px}}.track div{{background:currentColor;height:100%;opacity:.60}}.track i{{position:absolute;height:10px;top:3px;border-inline:2px solid #142e31;background:linear-gradient(transparent 4px,#142e31 4px 6px,transparent 6px)}}.track b{{position:absolute;top:50%;transform:translate(-50%,-50%);background:#142e31;border-radius:50%;width:10px;height:10px}}.scale100{{font-size:12px;color:#4c6261;margin:0 0 12px;border-top:1px solid #afbfba;padding-top:4px}}.lead{{font-size:19px}}.limit{{border-left:3px solid #ac653a;padding:0 0 0 14px}}.block{{margin:25px 0}}h1{{font-size:clamp(34px,5.6vw,53px)}}details{{padding:14px 0 0;margin-top:16px}}summary{{font-size:17px}}.block p{{margin:8px 0}}.note{{line-height:1.55}}@media print{{*{{print-color-adjust:exact;-webkit-print-color-adjust:exact}}header,figure,.block{{break-inside:avoid}}}}
</style>
<header><div class="kicker">Alignment research &nbsp; / &nbsp; {status} &nbsp; / &nbsp; {count} of 512 scored</div>
<h1>Where do alignment papers try to change AI behavior?</h1>
<p class="lead">Jev identified {a["eligible"]} papers that studied AI behavior alignment and described their own work that way. The weighted share studying model updates as a central focus was higher than the share studying external runtime supervision by <strong>{precision["gap"]*100:.1f} percentage points</strong> (95% sampling interval {low*100:.1f}–{high*100:.1f}).</p></header>
<figure aria-label="Weighted shares among eligible papers">
{bar("Changing the acting model’s parameters","parameters")}
{bar("Supervising the model at inference time","runtime")}
<div class="scale100"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>
<figcaption class="note">Weighted share of eligible papers with each central focus. The black lines show 95% sampling intervals. A paper can count in both groups ({q["both"]["share"]:.1%}) or neither ({q["neither"]["share"]:.1%}).</figcaption></figure>
<div class="block"><p><b>How large is the difference?</b> The estimated ratio is <strong>{ratio["ratio"]:.2f} to 1</strong> (95% sampling interval {ci(ratio)}). Equal shares are unlikely under the sampling model. The range includes ratios below two.</p>
{second}
<p class="limit"><b>What limits the claim?</b> The intervals treat Jev’s classifications as correct. Human validation is still pending. These findings describe paper counts within the sampled arXiv frame. They cannot establish how funding is distributed or which approach improves safety more.</p>
<p class="note">Seven primary arXiv categories · November 2021 through October 2026 · 47,431 matching titles or abstracts · {count} of 512 papers scored · {a["eligible"]} eligible</p></div>
<details><summary>How confident is the comparison?</summary>
<p>The paired, two-sided test of equal weighted totals gives <i>p</i> = {tested["1"]:.5f}. The tests against ratios of two and three give <i>p</i> = {tested["2"]:.3f} and {tested["3"]:.3f}. These tests cannot confirm a particular ratio. A paper with both labels contributes to both totals, so the calculation preserves their covariance.</p>
<p>As a check, {resample["replicates"]:,} stratified bootstrap replicates gave a 95% percentile interval of {resample["gap_percentiles"][0]*100:.1f}–{resample["gap_percentiles"][1]*100:.1f} percentage points for the gap and {resample["ratio_percentiles"][0]:.2f}–{resample["ratio_percentiles"][1]:.2f} for the ratio. This reuses the same model judgments.</p>
{pending}
<p><b>Where review matters most.</b> Only {stats["other_variant"]["eligible"]} qualifying papers came from the larger group of word variants. This group contributes {precision["other_variant_variance_fraction"]:.1%} of the estimated sampling variance of the log ratio. In an illustrative stress test, reversing {precision["reversals_to_include_parity"]} of its parameter-only labels to runtime-only would bring parity inside the 95% interval. This is a hypothetical error pattern.</p></details>
<details><summary>How sensitive is the result to the question?</summary>

<figure><div class="line scale"><span>Comparison</span><div class="axis">{''.join(f'<em style="left:{x(v)}%">{v}×</em>' for v in (1,2,4,8))}</div><span>Ratio &nbsp; 95% interval</span></div>
{''.join(chart_row(*pair) for pair in rows)}
<figcaption class="note">Each dot shows a parameter-to-runtime ratio. Horizontal lines mark sampling uncertainty. The vertical rule marks equal emphasis. The scale doubles at each step.</figcaption></figure>
<p>When any substantive use counts, the ratio falls to {a["any_intervention"]["ratio"]:.2f}. In a separate graded check, Jev assigned at least half the probability to a secondary or main investigation in {grade[0]:.1%} of cases for parameters and {grade[1]:.1%} for runtime.</p>
<p>Moving both eligibility cutoffs to 0.30 or 0.70 gives ratios of {stats["scope_threshold"]["0.3"]["ratio"]:.2f} and {stats["scope_threshold"]["0.7"]["ratio"]:.2f}.</p>
<p>With eligibility fixed, changing the binary focus cutoff from 0.50 to 0.30 gives {threshold["0.3"]["ratio"]:.2f}. Raising it to 0.70 gives {threshold["0.7"]["ratio"]:.2f}. The magnitude depends on the coding rule.</p>
</details><details><summary>Which papers qualified, and how were they weighted?</summary>
<h3>What the eligible papers studied</h3>
<p>{a["eligible"]} of {count} scored papers qualified. Each can study both approaches. A paper on evaluating behavior may study neither.</p>
<div class="scroll"><table><thead><tr><th>Central focus</th><th>Count</th><th>Weighted share</th><th>95% interval</th></tr></thead><tbody>{breakdown}</tbody></table></div>
<h2>Why weighting matters</h2>
<p>The draw sampled equal numbers from two unequal groups. Each paper in the larger group represents 10.48 times as many submissions as one from the smaller group. Of {len(borderline)} eligible runtime papers in the larger group, {close} had an author-framing score between 0.50 and 0.55. These decisions warrant close review.</p>
<div class="scroll"><table><thead><tr><th>Word matches</th><th>Population</th><th>Scored</th><th>Eligible</th><th>Ratio</th></tr></thead><tbody>{detail}</tbody></table></div>
<h3>Coverage and interpretation</h3>
<p>The frame covers 47,431 arXiv submissions with variants of <i>align</i> or <i>misalign</i> in the title or abstract, November 2021 to October 2026. Primary categories were cs.AI, cs.CL, cs.CV, cs.LG, cs.NE, cs.RO and stat.ML. Results cannot be generalized to publications outside this frame.</p>
<p>Jev 1.14.0 scored 69 questions per paper using extracted text across {stats["pages"]:,} pages. {stats["short_pages"]} pages contained fewer than 40 characters. Figures and equations may be missed. Both behavior relevance and author framing had to reach 0.50. The pilot informed the rubric. The analysis excluding the three overlapping IDs adjusts the stratum sizes to the nonpilot population.</p>
<p>The sampling intervals use stratified linearization with finite population corrections, treating model judgments and observed coverage as fixed. They omit systematic coding errors. The two known withdrawals concerned authorship and are flagged separately in the data. The language-model subset and alternative definitions are exploratory.</p></details>
<details><summary>Inspect all 512 sampled papers and their scores</summary>
<p class="note">Relevance and framing determine eligibility. The final two scores determine central focus. Select a title to open the arXiv entry.</p>
<input id="search" aria-label="Filter titles or arXiv IDs" placeholder="Title or arXiv ID"><select id="filter" aria-label="Filter classification"><option value="">All labels</option>{''.join('<option>'+v+'</option>' for v in ['Parameters','Runtime','Both','Neither','Outside scope','Unscored'])}</select> <output id="count">512 papers</output>
<div class="scroll"><table id="list"><thead><tr><th>Paper</th><th>Relevance</th><th>Framing</th><th>Parameters</th><th>Runtime</th></tr></thead><tbody>{''.join(evidence)}</tbody></table></div></details>
<script>
const query=document.getElementById("search"),filter=document.getElementById("filter"),output=document.getElementById("count");
function refresh(){{let n=0;for(const row of document.querySelectorAll("#list tbody tr")){{row.hidden=!!(filter.value && row.dataset.label!==filter.value)||!row.cells[0].textContent.toLowerCase().includes(query.value.toLowerCase());if(!row.hidden)n++}}output.textContent=n+(n===1?" paper":" papers")}}
query.addEventListener("input",refresh);filter.addEventListener("change",refresh);
</script></html>"""


def release(scores, dest):
    data = pd.read_csv(FROZEN / "draw.csv")
    table = pd.read_csv(scores, float_precision="round_trip")
    if "sampling_weight" in table:
        # Recompute from the released paper table even without any local cache.
        if set(table.paper_id) != set(data.paper_id) or len(table) != len(data):
            raise ValueError("The paper table must cover the entire frozen draw.")
        table = table.dropna(subset=["model"]).drop(
            columns=[
                *data.columns.drop("paper_id"),
                "known_withdrawal",
                "sampling_weight",
            ]
        )
    frame = data.merge(table, how="left", on="paper_id", validate="one_to_one")
    if (
        len(frame) != 512
        or frame.model.notna().sum() != len(table)
        or not table.model.eq("jev-1.14.0").all()
    ):
        raise ValueError("Draw or Jev version mismatch")
    summary = inspect(frame)
    summary["precision"] = quality(frame)
    primary = summary["observed_domain"]["ratio"]
    if not math.isclose(primary["ratio"], summary["precision"]["ratio"], rel_tol=1e-10):
        raise ValueError("Weighted ratios disagree")
    summary.update(
        pages=int(table.pages.sum()),
        short_pages=int(table.pages_under_40_chars.sum()),
        draw_sha256=digest((FROZEN / "draw.csv").read_bytes()),
        long_context=int(table.long_context.sum()),
        draw_size=len(frame),
    )
    frame["known_withdrawal"] = frame.paper_id.isin(WORD_DRAW_WITHDRAWALS)
    frame["sampling_weight"] = frame.N_h / frame.n_h
    dest.mkdir(exist_ok=True, parents=True)
    frame.to_csv(dest / "papers.csv", index=False)
    (dest / "estimates.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n"
    )
    second = ""
    judge = Path(scores).parent / "judge.csv"
    if not judge.exists() and dest == OUT:
        judge = OUT / "judge.csv"
    if judge.exists() and len(table) == len(frame):
        from alignment_word_compare import compare, comparison_html, load
        from alignment_word_review import build

        j, qwen = load(frame, judge)
        result = compare(j, qwen)
        (dest / "comparison.json").write_text(
            json.dumps(result, indent=2, allow_nan=False) + "\n"
        )
        if judge.resolve() != (dest / "judge.csv").resolve():
            (dest / "judge.csv").write_bytes(judge.read_bytes())
        build(j, qwen, dest)
        second = (
            comparison_html(result)
            + '<p class="note"><a href="review.html">Review a paper with model answers hidden</a> · 12 papers, four questions each. This targeted check cannot estimate field-wide accuracy.</p>'
        )
    (dest / "report.html").write_text(report(summary, frame, second))
    print(dest, len(table), "verified papers")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scores", type=Path, default=WORK / "checks/verified_scores.csv"
    )
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    release(args.scores, args.out)
