"""Publish an offline results page from released CSVs, with an optional SciPhi staging step."""

import argparse, json, re
from pathlib import Path
import pandas as pd
from expansion_results import load_tables, OUT, WITHDRAWN, labels
from expansion_review import blind, BATCH
from expansion_sensitivity import analyze
from alignment_word_review import stage


def pp(x):
    return f"{100*x:.1f}"


def interval(a):
    return " to ".join(pp(x) for x in a)


def prob(p):
    return "&lt; 0.001" if p < 0.001 else f"= {p:.3f}"


def ratio(x):
    return f"{x['ratio']:.2f} ({x['ratio_ci95'][0]:.2f}–{x['ratio_ci95'][1]:.2f})"


def row(label, r):
    return f'<tr><td>{label}</td><td>{r["eligible"]:,}</td><td>{r["parameter_share"]:.1%}</td><td>{r["runtime_share"]:.1%}</td><td>{pp(r["gap"])} ({interval(r["gap_ci95"])})</td></tr>'


def table(rows):
    return (
        '<div class="scroll"><table><thead><tr><th>Paper set · judge</th><th>Eligible</th><th>Updates</th><th>Runtime</th><th>Gap in points (95% interval)</th></tr></thead><tbody>'
        + "".join(row(*pair) for pair in rows)
        + "</tbody></table></div>"
    )


def bar(name, a):
    def measure(label, k, color):
        return f'<div class="measure"><span>{label}</span><div class="track"><i style="width:{a[k]:.3%};background:{color}"></i></div><b>{a[k]:.1%}</b></div>'

    return (
        f'<section><div class="line"><strong>{name}</strong><small>{a["eligible"]:,} eligible of {a["sample"]:,} read</small></div>'
        + measure("Model updates", "parameter_share", "#116858")
        + measure("Runtime controls", "runtime_share", "#b6532f")
        + f'<small>Gap of {pp(a["gap"])} percentage points · 95% interval {interval(a["gap_ci95"])}</small></section>'
    )


def render(d, j, m, q, checks=None):
    extra = ""
    if checks:
        broad = checks["broad_only"]["lower_judgment_per_paper"]
        lo, hi = broad["ci95"]
        extra = (
            f"<p>Applying that same rule to the broader wording group alone leaves "
            f"{broad['updates_only']} updates only versus {broad['runtime_only']} runtime only. "
            f"That is {100*broad['signed_mean']:.2f} extra update papers per 100 matches "
            f"(95% interval {100*lo:.2f} to {100*hi:.2f}). "
            "This exploratory check changes the labeling rule used for the preselected test.</p>"
        )
    a, b, c, h = d["jev"], d["qwen"], d["matched"], d["primary_holdout"]
    e = c["eligibility"]
    delta = c["paired_difference"]
    worst = c["adverse_label_choice"]
    common = c["fixed_both_eligible"]
    w, r = [c["common_scope"][k] for k in ("parameter_focus", "runtime_focus")]
    adverse = (
        "still excludes equal shares"
        if worst["ci95"][0] > 0
        else (
            "includes equal shares"
            if worst["ci95"][1] >= 0
            else "favors runtime supervision"
        )
    )
    eff = c["pairing"]
    both_positive = all(x["gap_ci95"][0] > 0 for x in (a, b))
    headline = (
        "Both judges found more papers on model updates"
        if both_positive
        else "Where do alignment papers focus?"
    )
    test = (
        "The fresh test supports a difference in this group."
        if h["p_two_sided"] < 0.05
        else "This test did not resolve a difference in this group."
    )
    keys = ["Outside scope", "Neither", "Updates", "Runtime", "Both"]
    jcode = labels(j)
    qcode = dict(zip(q.paper_id, labels(q)))
    records = [
        [
            p.paper_id[6:],
            p.title,
            p.versioned_pdf_url,
            int(jcode[i]),
            int(qcode.get(p.paper_id, -1)),
            int(p.paper_id in WITHDRAWN),
        ]
        for i, p in enumerate(j.itertuples())
    ]
    payload = json.dumps(records, ensure_ascii=False).replace("<", r"\u003c")
    variants = table(
        [
            (f"{nm} · {who}", x["strata"][k])
            for nm, k in [
                ("Other forms", "other_variant"),
                ("Narrow phrases", "named_phrase"),
            ]
            for who, x in [("Jev", a), ("Qwen", b)]
        ]
    )
    same = table(
        [("Both include · Jev", common["jev"]), ("Both include · Qwen", common["qwen"])]
    )
    sensitivity = d["alternative_jev"]["any_use"]
    count = len(j)
    matched = len(m)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Where alignment research intervenes · SciPhi</title>
<style>
*{{box-sizing:border-box}}html{{background:#fcfbf7;color:#163431;font:16px/1.53 system-ui,sans-serif;font-variant-numeric:tabular-nums}}body{{width:min(870px,91vw);margin:38px auto 80px}}header{{border-top:4px solid #116858;padding-top:14px}}.overline,small,figcaption,footer{{font-size:13px;color:#49615d}}.overline{{letter-spacing:.11em;text-transform:uppercase;font-weight:650}}
h1,h2{{font:normal clamp(38px,6.1vw,65px)/1.04 Georgia,serif;letter-spacing:-.036em;margin:19px 0}}h2{{font-size:30px}}.lead{{font-size:19px;max-width:760px}}a{{color:#095e54;text-underline-offset:3px}}p{{margin:13px 0}}
figure{{margin:24px 0 16px}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}section{{padding:17px;background:#edf2eb;border-top:1px solid #aebfb2}}.line,.measure,nav{{display:flex;justify-content:space-between;align-items:baseline;gap:9px}}.line{{margin-bottom:13px}}.line strong{{font-size:21px}}.measure{{font-size:14px;margin:9px 0;align-items:center}}.measure span{{width:114px}}.measure b{{width:53px;text-align:right;font-size:17px}}.track{{background:#d9e2d9;flex:1;height:14px}}.track i{{display:block;height:100%}}figcaption{{margin-top:9px}}aside{{padding:3px 19px;border-left:3px solid #af4e2c;background:#f8eee5;margin:20px 0}}
details{{padding:16px 0;border-top:1px solid #c8d2cc}}summary{{font-size:17px;font-weight:600;cursor:pointer}}.scroll{{overflow:auto}}table{{border-collapse:collapse;font-size:14px;width:100%;margin:12px 0}}td,th{{text-align:right;padding:8px 7px;border-bottom:1px solid #cbd6ce;white-space:nowrap}}td:first-child,th:first-child{{text-align:left}}th{{font-size:13px}}#items td:first-child{{white-space:normal;min-width:225px}}input,select,button{{font:inherit;color:inherit;background:white;border:1px solid #a3b2a7;padding:8px;border-radius:4px;max-width:100%}}button{{cursor:pointer}}button:disabled{{opacity:.4}}nav{{margin:12px 0;flex-wrap:wrap;align-items:center}}footer{{border-top:1px solid #c8d2cc;padding-top:12px}}@media(max-width:760px){{.grid{{grid-template-columns:1fr}}body{{margin-top:20px}}}}@media print{{details,footer{{display:none}}body{{margin:0 auto;width:95%;font-size:14px}}.grid{{grid-template-columns:1fr 1fr}}*{{print-color-adjust:exact}}}}
</style>
<header><div class="overline">Alignment research &nbsp; / &nbsp; {count:,} new papers &nbsp; / &nbsp; {matched:,} paired reads</div>
<h1>{headline}</h1>
<p class="lead">Among papers each judge classified as studying AI behavior alignment and describing their own work that way, how often did the authors focus on changing the model’s parameters or supervising it while it runs?</p></header>
<figure><div class="grid">{bar('Jev',a)}{bar('Qwen',b)}</div>
<figcaption>Weighted shares on a 0–100% scale. Each paper can study both approaches or neither. Intervals describe sampling uncertainty with the labels held fixed.</figcaption></figure>
<p>On the same {matched:,} papers, both models included <b>{e['both_yes']:,}</b>. Jev alone included {e['jev_only']:,}, Qwen alone included {e['qwen_only']:,}, and both excluded {e['both_no']:,}. The estimated gap differed by {pp(delta['gap_change'])} points (Qwen minus Jev, 95% interval {interval(delta['ci95'])}).</p>
<aside><p><strong>The test we chose before scoring.</strong> In the broader wording group, Jev included {h['eligible']} of {h['sample']:,} papers. The gap was {pp(h['gap'])} points (95% interval {interval(h['gap_ci95'])}, two-sided <i>p</i> {prob(h['p_two_sided'])}). {test}</p></aside>
<p>These estimates describe the number of papers in a defined arXiv population. They cannot establish funding, effort, effectiveness or which approach deserves more attention. Human validation remains open.</p>
<details><summary>What counted as alignment research?</summary>
<p>We searched titles and abstracts for forms of <i>align</i> or <i>misalign</i>. A judge had to find both a central question about aligning AI behavior with human intentions, values or constraints and a claim by the authors that their own contribution addressed it. Matching visual features or text representations alone falls outside scope.</p>
<p>Model updates include training objectives, fine-tuning, adapters and edits that change the acting model. External runtime supervision includes filters, monitors authorized to intervene, tool permissions and coordinating systems. Ordinary inference infrastructure and training-time supervision alone do not qualify. A study of evaluation or theory can qualify for alignment and receive neither focus label.</p>
<p>Across {d['pages']:,} pages, {d['short_pages']} had fewer than 40 extracted characters. Some diagrams and equations may be missing. Each paired request used the same title and extracted text, with no other judge’s ratings. Jev 1.14.0 answered 69 questions and we used a cutoff of 0.50. Qwen3 30B A3B Instruct 2507 answered the four shared questions with yes or no. The comparison varies both model and response format.</p></details>
<details><summary>How was the new sample drawn?</summary>
<p>We started with 47,431 arXiv submissions, November 2021 through October 2026, in cs.AI, cs.CL, cs.CV, cs.LG, cs.NE, cs.RO and stat.ML. We removed the 573 distinct submissions already in the pilot or main study. The estimates here concern the remaining <b>{d['word_matches']:,}</b>. The earlier 512 papers are kept separate.</p>
<p>The new sample contains 512 of 3,848 submissions matching narrow phrases such as “AI alignment” and 1,059 of 43,010 matching other variants. We weight each stratum by its population divided by the number sampled. Eligibility counts are unweighted. The primary test uses only the 1,059 other matches. The other comparisons are secondary.</p>
{variants}
<p>The primary test compares the weighted totals of updates and runtime controls with a two-sided paired test. Updates only contribute +1, runtime only −1 and all other papers zero. The gap divides this total by the estimated eligible count. A conditional binomial check on the {h['counts'][2]} versus {h['counts'][3]} discordant cases gives <i>p</i> {prob(h['conditional_binomial_p'])}.</p>
<p>Sampling intervals use stratified linearization with finite population corrections. A 100,000-replicate stratified bootstrap gave gap intervals of {interval(a['bootstrap']['gap_percentiles'])} points for Jev and {interval(b['bootstrap']['gap_percentiles'])} for Qwen.</p></details>
<details><summary>What changes when the judges agree on eligibility?</summary>
{same}
<p>Among papers included by both, positive agreement was {w['positive_agreement']:.1%} for updates ({w['both_yes']} joint yes decisions) and {r['positive_agreement']:.1%} for runtime ({r['both_yes']} joint yes decisions). This is twice the shared yes count divided by all yes votes. These unweighted agreement rates cannot measure accuracy.</p>
<p><strong>Why pair the readings?</strong> The estimated standard error for the difference between judges’ gaps was {pp(eff['paired_se'])} points. With the same number of ratings on disjoint random samples, the projected standard error is {pp(eff['disjoint_se'])} points. This comparison uses the observed within-group covariance. Agreement can reflect shared errors.</p>
<p><strong>Adverse check.</strong> Take whichever judge contributes less evidence for parameter updates on each paper. The estimated excess is {pp(worst['net_per_word_match'])} update papers per 100 word matches (95% interval {interval(worst['ci95'])}). This interval {adverse}. The denominator includes excluded papers, unlike the main comparison.</p>{extra}</details>
<details><summary>How much do the definitions matter?</summary><p>The weighted ratio of model updates to runtime focus was {ratio(a)} for Jev and {ratio(b)} for Qwen. Parentheses show 95% sampling intervals. A broader Jev rule counting any substantive use gives {sensitivity['ratio']:.2f} ({sensitivity['ci95'][0]:.2f}–{sensitivity['ci95'][1]:.2f}).</p>
<p>Excluding {len(WITHDRAWN)} known withdrawals gives gaps of {pp(d['without_known_withdrawals']['jev']['gap'])} points for Jev and {pp(d['without_known_withdrawals']['qwen']['gap'])} points for Qwen. The primary sample retains these IDs using accessible previous versions.</p></details>
<details><summary>Explore the {count:,} papers and compare labels</summary><nav><input id="query" type="search" aria-label="Search title or arXiv ID" placeholder="Search title or arXiv ID"><select id="filter" aria-label="Filter by agreement"><option>All papers</option><option>Different eligibility</option><option>Different focus, both eligible</option><option>Either flags runtime</option><option>Known withdrawals</option></select></nav>
<div class="scroll"><table><thead><tr><th>Paper</th><th>Jev</th><th>Qwen</th></tr></thead><tbody id="items"></tbody></table></div>
<nav><button id="prev">Previous</button><output id="count"></output><button id="next">Next</button></nav></details>
<footer><a href="review.html">Review papers blind</a> &nbsp; · &nbsp; <a href="study.csv">Paired labels</a> &nbsp; · &nbsp; <a href="estimates.json">Statistics</a><p>Selection and scoring are reproducible from the archived draw, text hashes and individual ratings. The review queue includes joint exclusions and disagreements.</p></footer>
<script>
const data={payload}, labels={json.dumps(keys)}, $=id=>document.getElementById(id);
let start=0;
function refresh(){{
 const term=$('query').value.toLowerCase(),f=$('filter').selectedIndex;
 const a=data.filter(([id,t,url,x,y,z])=>(id+' '+t).toLowerCase().includes(term)&&[true,y>=0&&!!x!==!!y,x>0&&y>0&&x!==y,x>=3||y>=3,!!z][f]);
 $('items').replaceChildren(); for(const [id,title,url,x,y,z] of a.slice(start,start+20)){{
 const tr=$('items').insertRow(),link=document.createElement('a'); link.href=url;link.textContent=title+(z?' (withdrawn)':'');tr.insertCell().append(link);
 tr.insertCell().textContent=labels[x];tr.insertCell().textContent=labels[y]||'Unread';
 }}
 $('prev').disabled=!start;$('next').disabled=start+20>=a.length;
 $('count').textContent=a.length?(start+1)+'–'+Math.min(start+20,a.length)+' of '+a.length:'No matches';
}}
$('prev').onclick=()=>{{start-=20;refresh()}};$('next').onclick=()=>{{start+=20;refresh()}};
$('query').oninput=$('filter').onchange=()=>{{start=0;refresh()}};refresh();
</script></html>"""


def build(d, j, m, q, out):
    blind(m, q, out)
    study = j[
        [
            "paper_id",
            "stratum",
            "N_h",
            "n_h",
            "title",
            "versioned_pdf_url",
            "text_sha256",
        ]
    ].copy()
    study["known_withdrawal"] = study.paper_id.isin(WITHDRAWN)
    for k, data in [("jev", j), ("qwen", q)]:
        scores = data.set_index("paper_id")
        study[k + "_outcome"] = study.paper_id.map(
            dict(
                zip(
                    data.paper_id,
                    labels(data).map(
                        {
                            0: "excluded",
                            1: "neither",
                            2: "parameters only",
                            3: "runtime only",
                            4: "both",
                        }
                    ),
                )
            )
        )
        for col in [
            "behavior_alignment",
            "authors_claim_alignment",
            "parameter_focus",
            "runtime_focus",
        ]:
            study[k + "_" + col] = study.paper_id.map(scores[col])
    study.to_csv(out / "study.csv", index=False)
    checks = None
    if len(j) == len(q):
        checks = analyze(out)
        (out / "sensitivity.json").write_text(
            json.dumps(checks, indent=2, allow_nan=False) + "\n"
        )
    (out / "report.html").write_text(render(d, j, m, q, checks))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=OUT)
    p.add_argument("--stage-site", type=Path)
    args = p.parse_args()
    build(
        json.loads((args.source / "estimates.json").read_text()),
        *load_tables(args.source),
        args.source,
    )
    if args.stage_site:
        stage(args.source, args.stage_site, BATCH)
