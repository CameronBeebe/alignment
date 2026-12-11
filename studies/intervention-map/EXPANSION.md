# Comparing two judges on fresh alignment papers

[Open the study](results/alignment-word-expansion/report.html) · [Paired ratings](results/alignment-word-expansion/study.csv) · [Statistics](results/alignment-word-expansion/estimates.json) · [Blind human review](results/alignment-word-expansion/review.html)

**The direction replicated. The size of the gap depended on the judge.** In 1,571 new arXiv papers, both models more often identified parameter updates as a central focus than external runtime supervision among papers they classified as self-identified AI behavior alignment research.

| Full-text judge | Eligible papers | Parameter updates | Runtime controls | Gap, percentage points (95% sampling interval) |
|---|---:|---:|---:|---:|
| Jev | 548 | 48.1% | 18.4% | 29.7 (21.6–37.8) |
| Qwen | 847 | 80.8% | 13.2% | 67.6 (62.5–72.7) |

The two models included 525 papers in common. Restricting both to those papers still yielded gaps of 29.1 points for Jev and 59.5 for Qwen. Estimates use sampling weights. Both focus labels can apply to one paper. The intervals condition on the ratings and cannot capture shared errors.

**The preselected test** used only the 1,059 broader wording matches. Jev included 141, of which 58 studied parameter updates only, 25 runtime supervision only, four both and 54 neither. The gap was 23.4 points (95% sampling interval 11.5–35.3, two-sided p = 0.00024). The ratio was 2.14 (1.41–3.24).

**How robust is the direction?** Choosing the less favorable judge on every paper still yielded 2.69 more update papers per 100 word matches (95% interval 0.93–4.44). This deliberately adverse scenario includes all word matches in its denominator. Under Jev's broader measure of any substantive use the ratio fell to 1.43 (1.24–1.65). Excluding six known withdrawals moved either judge's estimated gap by less than 0.1 point. No result establishes how attention should be allocated.

**Why read the same papers?** On this sample, the estimated standard error for the difference between judges' gaps was 3.95 points. For disjoint random samples at the same per-judge sizes we project 4.92 points, so pairing reduces estimated variance by about 36%. This precision gain concerns the comparison between judges. We cannot infer which model is more accurate from the size of its estimate.

## What is new

The previous [512-paper study](ALIGNMENT-WORDS.md) found an estimated 33.0 percentage point gap. Jev applied two eligibility questions to all 512 submissions and included 240. Qwen evaluated a random subset of 160 of the same submissions. Jev included 54 of those and Qwen included 91. The matched subset was a measurement check. It contributed no new submissions.

For this study, the full-text judges receive the same new papers, each without the other's labels. This design lets us ask whether a disparity persists on new papers, and whether the same papers are classified similarly. Using only separate groups for the two judges would introduce differences in paper composition when comparing the judges. The useful independent holdout is a fresh sample of papers that neither judge has already rated for this comparison. Both models could share training data and errors.

## Population and sampling

The frame covers November 2021 through October 2026, with primary arXiv category cs.AI, cs.CL, cs.CV, cs.LG, cs.NE, cs.RO or stat.ML. The unit is a submission ID, irrespective of how many versions exist. A whole-word variant of *align* or *misalign* must appear in the title or abstract. The [narrow rule](rules.py) identifies phrases such as *AI alignment* and *aligning language models*. This is a sampling rule. Eligibility additionally requires a substantive focus on aligning AI behavior with human intentions, preferences, values, constraints or authorized action and explicit framing of the authors' own contribution in these terms.

| Wording group | Original population | Prior pilot or 512 | Remaining frame | Fresh sample | Weight per paper |
|---|---:|---:|---:|---:|---:|
| Narrow phrases | 4,133 | 285 | 3,848 | 512 | 7.516 |
| Other variants | 43,298 | 288 | 43,010 | 1,059 | 40.614 |
| Total | 47,431 | 573 | 46,858 | 1,571 | |

The 64-paper pilot and 512-paper study shared three submissions. Excluding their union keeps the new inference conditional on the earlier studies, including decisions based on those studies. In each remaining group, we ranked the full arXiv IDs by SHA-256 of a fixed salt followed by the ID and took the lowest ranks. Inference treats this as random ordering within each group. The [earlier holdout design](data/alignment-word-holdout/design.json) and [expanded design](data/alignment-word-expansion/design.json) preserve sample sizes, salts, endpoint and the instrument fingerprint. These are local records, without independent time stamping or public preregistration. The earlier or pilot ratings do not enter the new test.

## Endpoints

The one primary test is the two-sided test of equal parameter-focus and runtime-focus totals in the 1,059 broader matches under Jev's frozen 69-question instrument. The threshold is 0.05. This cohort addresses the largest source of sampling uncertainty in the earlier estimate. Report the test regardless of direction and keep the estimates for the two strata together secondary. The second model, within-stratum comparisons, alternative measures and stress tests are robustness checks. Their intervals are pointwise. No additional finding is substituted for the primary test.

Let E denote eligibility, P parameter focus and R runtime focus. Jev's two scope scores must both reach 0.50. Each focus score independently qualifies at 0.50. Qwen gives booleans on the same four [questions](alignment_word_focus.py). A paper can count in both focus totals or neither. Both judges see the same title and verified text. They differ in model, instrument length and response format. Any difference between the two combines these influences. Scores need not be calibrated probabilities.

For each eligible paper the signed contribution is P − R. Other papers contribute zero. Test the estimated signed total against zero using its design-based standard error and a two-sided t reference distribution. The conditional binomial test restricted to the two discordant cells is a secondary check that assumes exchangeable signs under equality. The share difference is the estimated signed total divided by the estimated eligible total. Sampling weights are the remaining group size divided by the sample size. Retain every sampled paper in the variance calculation. A linearized residual for a share difference g is E(P − R − g) divided by the estimated eligible total. For a ratio, linearize the log ratio, retaining the covariance of both labels. The finite-population variance for residual u is the sum over groups of N²(1/n − 1/N) times the sample variance of u. We use Satterthwaite degrees of freedom across groups. The [bootstrap](alignment_word_precision.py) independently resamples the five joint outcomes within each group, preserving the sampling fractions.

For the comparison of judges, subtract the two linearized residuals on the same paper before computing the variance. In a hypothetical allocation with the same number of reads per judge and disjoint random samples, the covariance of the sample means in a group would instead be −S₁₂/N, with S₁₂ estimated by the paired sample covariance. The reported gain in precision concerns the *difference between judges*. No calculation treats two readings of one paper as independent papers. A Qwen-only group could expand Qwen's coverage if extra Jev calls were expensive. At the observed rates both measurements on the entire sample fit the planned budget.

The adverse check selects the smaller of the two signed contributions per paper, allowing a different judge to prevail on each paper. It reports a signed total per 100 word matches, including exclusions. It permits disagreement on eligibility, while assuming one of the two observed contributions is acceptable. Shared omissions or a third classification outside that pair can invalidate that assumption. Positive agreement is twice the joint yes count divided by both yes counts added together. Counts and agreement rates are unweighted unless explicitly labeled.

## Where does the result become uncertain?

These [additional checks](results/alignment-word-expansion/sensitivity.json) were chosen after seeing the estimates. Reproduce them with `python expansion_sensitivity.py`. They do not change the preselected test.

- **Changing the judge paper by paper.** Apply the lower of the two signed contributions to just the 1,059 broader matches. There are 54 update-only and 48 runtime-only contributions. The excess is 0.57 papers per 100 matches (95% sampling interval −1.28 to 2.42). This includes zero. The positive lower bound for this rule on the combined population depends on including the narrow group. The original Jev test uses one fixed judge throughout.
- **Hypothetical errors.** Within Jev’s 141 eligible papers in the broader group, reversing eight update-only papers all the way to runtime-only would put zero inside the 95% interval for the signed total. Seven such reversals would leave zero outside. Qwen made this exact reversal on none of those 58 papers. This calculation holds the other contributions fixed. It gives no probability for shared mistakes and does not address missed eligibility.
- **Omitting a group.** Remove each primary category and each calendar year in turn, retaining the original sampling weights on the remaining submissions. Across these 13 omissions the weighted eligible-paper gap ranges from 24.4 to 37.5 points for Jev and 64.1 to 77.7 for Qwen. These are ranges of point estimates. Some individual groups are tiny and the endpoint years are partial. This does not establish a positive gap within each group.

## Human review

The [new queue](results/alignment-word-expansion/review.html) presents up to 24 papers with four questions apiece. Within each wording group we sample up to three from each of four mutually exclusive cells, in priority order.

1. Both judges excluded the paper.
2. Either judge included it and flagged runtime supervision.
3. The final classifications otherwise differ.
4. The judges agree on another eligible classification.

Hash ordering selects papers and shuffles their presentation. The queue hides both model outputs. Consult the paper, record uncertainty explicitly and keep the optional stance field separate. Offline ratings stay in the browser until exported. The [key](results/alignment-word-expansion/review-key.csv) links item IDs to exact text hashes and questions. The [design table](results/alignment-word-expansion/review-design.csv) includes the original paper weight multiplied by the inverse within-cell review probability. Each paper's weight applies once across its four answers. A partial convenience review can expose errors. It cannot validate population-wide accuracy. For a reference standard, use independent readers and a predeclared rule for resolving disagreements. No human labels enter these estimates.

The [SciPhi batch](results/alignment-word-expansion/alignment-fresh-v1.json) uses the site's five-point queue format. To stage a preview in a clean local checkout, run `python expansion_report.py --stage-site /path/to/sciphi-pro`. It refuses to overwrite an existing study. No public deployment or live response write is involved.

## Reproduction

From the intervention-map directory, regenerate the statistical report offline using the published CSV files.

```sh
python expansion_results.py
python expansion_report.py
python -m unittest discover
```

With the original catalog and environment, the acquisition and audit steps are as follows. Keep the two original frozen draws in place. The budget ledger lives with the cache and must be retained for retries. Only the scoring line using `--run` spends credits.

```sh
python alignment_word_extension.py ../../../cache/catalog.sqlite
python expansion_plan.py ../../../cache/catalog.sqlite
python expansion_fetch.py
python expansion_retry.py
python expansion_repair.py
python expansion_score.py --run --workers 14
python expansion_results.py --verify-cache
python expansion_report.py
HF_HUB_OFFLINE=1 python expansion_embed.py
```

For one 32-page paper, [2412.00577](https://arxiv.org/abs/2412.00577), Qwen rejected 2,286,269 bytes of text because of PDF layout padding. We collapsed runs of 64 or more ASCII spaces to a single space, verified the page markers and every whitespace-delimited token in order, and used the same 215,883 bytes for both judges. The [first Jev reading](results/alignment-word-expansion/padding-check.json) is retained separately. This was in the narrower group and could not change the primary broad-group result. One paper with no title in its PDF passed a fixed hash and complete 1,326-character normalized abstract check. A differently titled PDF was verified against its author list and versioned arXiv record.

The passage embeddings are an optional local derivative. Regenerate them with the last command above. Neither full PDF texts nor the large passage matrices are required to rerun the analysis from the CSVs.

The [draw](data/alignment-word-expansion/draw.csv) preserves title and abstract at sampling time. Extraction checks paper identity and uses all available PDF pages. Figures, equations and text in images can be lost. Missing latest PDFs may have accessible previous versions, including withdrawn submissions. The release identifies the source URL, PDF hash, text hash, page count, request hashes and model IDs. Versioned links are provided when the edition can be identified. A future download can change, so compare hashes before attempting identical reproduction. Cache verification checks the payload against the previously recorded request. Model output may vary on a new API run.

Successful responses, failure records and pre-call reservations are cached separately. New scoring ceilings are $3.25 for Jev and $5.40 for Qwen. Ambiguous failures retain a maximum-cost reservation. Completing the expansion used about $5.26, including the layout retry. The [ledger summary](results/alignment-word-expansion/billing.json) distinguishes reported usage and outstanding reservations. OpenRouter returns the cost. Jev cost is estimated from input tokens at $0.042 per million using [TypeSafe's posted rate](https://docs.typesafe.ai/models). No funding or effectiveness conclusions follow from these paper counts.
