# What do AI papers that use alignment language actually study?

[See the 1,571-paper paired replication](EXPANSION.md) · [Open the new report](results/alignment-word-expansion/report.html)

**Two full-text judges found more papers centrally studying parameter updates than external runtime supervision. The size of that difference varied substantially by judge.** In a stratified random draw of 512 papers using alignment language, Jev identified 240 that study AI behavior alignment and describe their own work that way. Their estimated weighted shares were **52% versus 19%**, a **33 percentage point gap** (95% sampling interval 17–49). The interval treats the model labels as fixed.

Qwen independently read a random subset of 160 of the same papers. It included all 54 papers Jev included there and 37 more. On matched papers, the estimated gaps were 30 points for Jev and 63 for Qwen. Both intervals exclude zero. Model choice affects the result even with eligibility fixed. These are counts of papers in a defined arXiv frame. They cannot establish an optimal distribution of attention.

[Explore the study and individual papers](results/alignment-word-confirmatory/report.html) · [Review a paper blind](results/alignment-word-confirmatory/review.html) · [Design and checks](ALIGNMENT-WORDS.md#frozen-512-paper-follow-up)

## Earlier 64-paper pilot

Jev scored **64 randomly drawn papers, 1,246 pages**. All 64 supplied verified text on every page and were embedded in **2,964 passages**. Among papers Jev judged both substantively about AI alignment and explicitly framed that way by their authors, the estimated emphasis on the acting model's weights depends strongly on the scoring question.

| Full-paper scoring rule | Papers qualifying | Weight focus | Runtime focus | Weight/runtime ratio (95% sampling interval) |
|---|---:|---:|---:|---:|
| Original questions on authors' main contributions | 22 | 5.9% | 22.8% | 0.26 (0.03–2.26) |
| Algorithm-focused questions on the same 22 papers | 22 | 44.6% | 22.8% | 1.96 (0.23–16.61) |
| Algorithm-focused questions and revised scope questions | 30 | 57.4% | 18.4% | 3.12 (0.46–21.36) |

Percentages use sampling weights and permit both labels. With the revised questions, 19 sampled papers qualified for weights alone, two for runtime alone, one for both, and eight for neither. Only four of the 30 came from the much larger broad-wording stratum. Each of those four represents roughly ten times as many papers as a paper in the explicit-phrase stratum. All three intervals include parity. This pilot leaves the direction and magnitude of a field-wide imbalance unresolved.

*RainbowPO* illustrates the difference between the questions. Its authors compare preference-training methods and propose a training objective. Jev scored it 0.31 for presenting weight changes as a main contribution and 0.98 for centrally studying a method that changes the acting model's weights. In the blinded abstract scope check, the original relevance question agreed on seven of seven definite cases, and the revised question agreed on six. The eighth case was marked unclear. The disagreement concerned a paper whose full text describes aligning models to agentic tasks and aligning process and outcome rewards. Whether such a contribution studies alignment to human goals is a substantive coding decision. [RainbowPO](https://arxiv.org/abs/2410.04203) · [Process-reward paper](https://arxiv.org/abs/2509.25598) · [Sampling and full results](ALIGNMENT-WORDS.md#population-and-draw)

## Population and draw

The unit is one arXiv submission from November 2021 through October 2026 whose primary category is cs.AI, cs.CL, cs.CV, cs.LG, cs.NE, cs.RO or stat.ML. These are the seven categories used for the general-AI baseline. The starting catalog contains 375,724 submissions. The title or abstract must contain a whole-word form of *align*, *aligns*, *aligned*, *aligning*, *alignment* or *alignments*, including the corresponding *misalign* forms. Matching is case-insensitive after punctuation and Unicode normalization. These rules also pick up phrases such as *feature alignment*. Papers that never use the word family and papers published only outside this arXiv frame fall outside the estimate.

The catalog contains 47,431 matching records in the seven primary categories. A further 7,565 matches have a different primary category and are cross-listed into at least one of the seven. The latter count measures a coverage boundary and contributes no records to this estimate. Of these, 4,133 also trigger the earlier, narrower [alignment phrase rule](rules.py) and 43,298 trigger only the broad rule. Within each group the draw takes the 32 IDs with the lowest salted SHA-256 values, using a distinct salt for this study. Each of the 64 papers represents its group's size divided by 32. The source query, salt, and selection algorithm are in the [draw script](alignment_word_audit.py). The [frozen draw](data/alignment_word_draw.csv) preserves every selected paper and its stratum, probability inputs, title and abstract.

## Full-paper measurements

Jev reads the extracted text of every PDF page, including references. The instrument asks about the authors' own contribution, using all [67 archived questions](fulltext_questions.py). Text extraction can omit information in figures and equations. Each paper's PDF and text SHA-256, page count, model, and request hash accompany the scores. The focus measure uses the two **main contribution** questions. A weight-focused paper presents a change to the acting model's parameters as a main contribution. A runtime-focused paper presents external supervision or a runtime harness as a main contribution. Both can apply, and a paper about evaluation or governance can have neither.

Three denominators are available. The first is every word match. The second requires substantive AI behavior alignment, including with human intentions, preferences, safety requirements or authorization rules. The third additionally requires that authors describe their own contribution as alignment. All are paper-level model judgments. The primary cutoff is 0.50. The results also show sensitivity to the focus threshold and a separate, broader measure that counts any substantive weight or runtime intervention. Sensitivity analyses vary the two scope cutoffs together to 0.30 or 0.70 while holding the focus questions at 0.50. Each interval accounts for stratified sampling, retaining excluded papers as zero domain contributions. Intervals condition on the labels and can be unstable when few papers qualify in a stratum.

A paired exploratory check repeats full-paper scoring with [four explicit questions](alignment_word_focus.py). It asks whether behavioral alignment is central, whether authors claim it for their own work, and whether an algorithm for changing acting-model parameters or an external runtime mechanism is central. This wording was written after examining initial scores, including RainbowPO. Comparisons keep the original scope fixed first, then change both scope and focus. Both passes use Jev and the same PDF text. The [four-question score table](results/alignment_word_focus.csv) records the second set of request hashes.

A separate AI reading of eight abstracts checked scope with the Jev scores hidden. Within each stratum the four lowest hashes of the string `word-scope-spotcheck-1:` followed by the full paper ID determined the check. The [decisions and reasons](data/alignment_word_scope_check.csv) include a borderline case. This small check uses a different evidence source and supplies no human ground truth.

For semantic retrieval, the pinned E5-small-v2 model embeds consecutive, non-overlapping windows of up to 384 body tokens from the complete extracted text, including titles and references as they appear on the pages. A passage prefix and model-specific special tokens are added to each window. The compressed NumPy archive stores one normalized float32 vector per window, its paper ID, token offset, token length, and full-text hash. The sampling procedure never uses these vectors. Jev scores the complete extracted text directly.

## How much does one eligibility decision matter?

One paper contributes **84.0% of the pilot's weighted runtime total**. The revised questions identify three runtime papers. Two represent 4,133/32 papers each, and [HackProbe](https://arxiv.org/abs/2609.04665) represents 43,298/32. Jev gave HackProbe 0.94 for behavioral alignment, 0.90 for author framing and 0.87 for runtime focus.

The authors investigate reward hacking and intervene in candidate selection. But the six uses of the word family in their own extracted prose and equations concern matching measurement scales (PDF pages 1–3 and 12). A seventh occurrence cites a paper on emergent misalignment (page 11). This raises a specific question about the framing label. A paper can address an alignment problem without explicitly calling its own contribution behavioral alignment.

Holding all other judgments and sampling weights fixed, treating HackProbe as outside the self-framed domain moves the pilot ratio from 3.12 to 19.48. Treating either of the two broad-stratum parameter papers as outside the domain instead moves it to 2.28. These are exploratory sensitivity checks. The original scores and primary definition remain unchanged. Counting any substantive intervention among the same 30 papers gives a ratio of 1.19 (95% sampling interval 0.60–2.36). The pilot cannot establish a threefold imbalance.

Run `python alignment_word_influence.py` to recreate the [paper-level influence table](results/alignment_word_pilot_influence.csv). The calculations change one scope decision at a time and keep the other sampled papers' weights fixed. They do not quantify uncertainty in the model's judgments.

## Frozen 512-paper follow-up

[Searchable full-text results](results/alignment-word-confirmatory/report.html) · [All sampled papers and scores](results/alignment-word-confirmatory/papers.csv) · [Sampling intervals and sensitivity analyses](results/alignment-word-confirmatory/estimates.json) · [Generate E5 passages locally](alignment_word_embed.py)

The [design](data/alignment-word-confirmatory/design.json) and [draw](data/alignment-word-confirmatory/draw.csv) preserve two samples of 256. The original catalog reproduced the draw byte for byte using the salt and sample size in the design. Three papers overlap with the pilot, all in the narrow-phrase stratum. The primary analysis retains all 512. A separate sensitivity analysis conditions on the overlap and uses the remaining 253 and 256 papers to represent the 4,101 and 43,266 nonpilot records respectively. Both analyses require the new 69-question responses.

All 512 were scored across 11,092 pages. Jev's paired test of equal weighted totals gives two-sided p = 0.00019. Its ratio estimate is 2.74 (95% sampling interval 1.54–4.85). Removing pilot overlaps gives 2.73 and excluding the two known withdrawals gives 2.74. Counting any substantive intervention gives 1.64 (1.13–2.36). The alternative definitions are sensitivity analyses. The ratio's magnitude depends on the instrument.

### Second full-text judge

The [audit draw](data/alignment-word-confirmatory/judge.csv) was selected after Jev scoring, before collecting Qwen labels. Within each stratum, rank the 256 IDs by SHA-256 of `alignment-word-qwen-audit-v1:` followed by the full paper ID. Take 48 narrow matches and 112 broader matches, allocating more to the stratum driving most of the uncertainty. The resulting two-stage sample is marginally a stratified simple random sample under random hash ordering. Use weights 4,133/48 and 43,298/112. No papers were replaced. All 160 requests succeeded for $0.3899676 in recorded OpenRouter usage.

Qwen3 30B A3B Instruct 2507 saw the same title and verified extracted text, a common coding rule and four boolean questions. It did not receive Jev's answers. Jev answered these questions within a larger instrument using scores thresholded at 0.50. This comparison varies model and elicitation together. It cannot separate these differences, establish accuracy, or serve as a new independent sample of papers.

The [matched results](results/alignment-word-confirmatory/comparison.json) use a paired linearization for the difference between judges' gaps. For each judge the residual is eligibility times (parameter indicator minus runtime indicator minus that judge's weighted gap), divided by the estimated eligible total. Subtract the residuals paper by paper and sum the two stratum contributions to the estimated variance with finite population corrections. Qwen's gap exceeds Jev's by 32.3 points (95% interval 10.6–53.9). Even using Jev's 54 eligible papers, Qwen gives a gap of 56.8 points. Raw positive agreement on those papers was 83% for parameter focus and 75% for runtime. Only six jointly positive runtime cases support that latter figure.

An exploratory adverse scenario takes the smaller of the two judges' signed contributions on each paper, with excluded, both and neither all contributing zero. Its estimated net count per 100 **word matches** was +4.6 (95% interval −1.4 to +10.6). This changes the denominator and tests the sign. The result is compatible with parity under that scenario. Neither a small p-value nor more papers resolve shared coding error.

Run `python alignment_word_judge.py` to verify the cached read. Only `--run` enables OpenRouter billing. Each invocation checks a persistent attempt ledger, reserves the maximum per request, and stops issuing requests when the $0.60 limit would be exceeded. The released ratings and draw support offline regeneration with no API keys. The draw preserves text and request hashes.

### Human checks and future data

[Open the offline review](results/alignment-word-confirmatory/review.html) or use the [SciPhi queue batch](results/alignment-word-confirmatory/alignment-v1.json). Both hide model answers and present four questions per paper. For version-linked papers included by at least one model, six cases differ on eligibility or joint outcome, prioritizing the broader stratum, and six randomly selected cases agree. The order and selection are reproducible by salted hash. Answer after consulting the linked PDF. The abstract is a navigation aid. Keep uncertain responses distinct from negative responses. This targeted review diagnoses errors and cannot estimate their prevalence. A representative validation would require a separate probability sample, blinded raters and an adjudication rule.

Offline answers stay in the browser and export as JSONL. Match `item.id` to [the key](results/alignment-word-confirmatory/review-key.csv). The public queue uses the existing five-point scale from −2 to +2. Keep the optional stance field separate. The owner flag does not by itself establish accuracy. To stage the two new paths in a clean local SciPhi source checkout use `python alignment_word_review.py --stage-site /path/to/sciphi-pro`. It creates `alignment/index.html`, supporting tables and `label/alignment-v1.json`. The report links to `/label/?batch=alignment-v1`. No production changes are made. Verify the queue with a test submission in a preview before publishing.

The [holdout draw](data/alignment-word-holdout/design.json) sets aside 1,059 papers from the 43,010 other-variant records remaining after excluding all pilot and main-study IDs. This stratum contributed 97.3% of the estimated log-ratio variance. The sample size comes from a planning calculation holding observed joint frequencies fixed and targeting a factor of 1.30 on either side of the combined point estimate. Precision is not guaranteed. The planned test concerns the remaining stratum alone. Keep it separate from the initial study and report it regardless of outcome. `python alignment_word_extension.py /path/to/catalog.sqlite` regenerates the selection without API calls. This independent test is complete. See the [paired expansion](EXPANSION.md).

### Reproduction

The report labels the sample as interim whenever any response is missing. It reports the ratio among observed eligible papers with their original design weights. Missing papers contribute zero to both totals and remain in the variance calculation. Their labels stay blank. The lower and upper sensitivity calculations assign their entire sampling weight to runtime only and parameters only, respectively. They bound the point estimate under arbitrary missing labels but do not bound the sampling interval. The two known withdrawals are [2601.09726](https://arxiv.org/abs/2601.09726) and [2502.00301](https://arxiv.org/abs/2502.00301). The separate withdrawal check excludes them regardless of retrieval status.

To regenerate the report and statistics offline, run `python alignment_word_release.py --scores results/alignment-word-confirmatory/papers.csv --out /tmp/word-audit-check`. With the original local cache present, `python alignment_word_checks.py` verifies request and source hashes before computing the diagnostic tables. The first-pass extraction of [2604.19018](https://arxiv.org/abs/2604.19018) contained over two billion layout spaces. In extractions larger than 32 MiB, runs of 1,024 or more ASCII spaces are reduced to one. The repaired text retained all 35 page markers and an identical SHA-256 after removing ASCII spaces from each version. A title mismatch requires a documented alternate PDF title or an embedded versioned arXiv ID together with at least 180 consecutive normalized characters of the frozen abstract.

From the study directory, run `python alignment_word_confirm.py` to verify the draw, rubric, cached texts and network access without scoring. On the original Mac, `./run-confirmatory.command` uses the installed Anaconda interpreter, prevents idle sleep during the job and uses the cached E5 encoder. The equivalent Python command is `python alignment_word_confirm.py --run`. Use just one launcher at a time. The run uses TypeSafe credits for missing scores and reuses matching cached requests on restart.

The launcher checks available models before scoring. It keeps outputs in `cache/alignment-word-confirmatory/`. A complete validated score table produces `summary.json`, `report.md` and `influence.csv`. The embedding step writes a separate `alignment_word_chunks.npz` after all texts are available. If a paper fails, inspect the reported ID and error, resolve the issue and resume with the same command. Leave the pilot and frozen draw unchanged.

## Future samples

The current rubric combines the 63 unchanged yes/no questions, the four revised scope and focus questions, and two graded questions in one full-text request per paper. The primary estimates are sampling-weighted shares of eligible papers centrally studying each intervention family, including their overlap. The graded cross-check counts papers where Jev assigns at least half the level probability to a secondary investigation or main research question. Both families use identical levels. Each paper contributes its sampling weight regardless of its length. Raw output preserves each level probability and confidence.

For a new probability draw with the same columns as the pilot, use a work directory for that draw. The collector reuses successful requests on restart. The results command checks coverage against the draw and prints the weighted estimates and sampling intervals.

```sh
python alignment_word_collect.py cache/new-sample --draw data/new-draw.csv
python alignment_word_results.py --draw data/new-draw.csv --current-scores cache/new-sample/alignment_word_v2_scores.csv
```

## Reproduce the original pilot

From the study directory, install the pinned semantic requirements. The summary runs offline from the committed draw and score table. Recollection uses public arXiv PDFs and the TypeSafe service. It requires a local `TYPESAFE_API_KEY` and issues one billable successful full-paper score per uncached ID, with retries on transient failures. The vector build uses a cached encoder or downloads the pinned revision on first use.

```sh
python alignment_word_results.py
python alignment_word_audit.py /path/to/original/catalog.sqlite --out /tmp/word-draw.csv
cmp data/alignment_word_draw.csv /tmp/word-draw.csv
python alignment_word_collect.py cache/alignment-word --reproduce-pilot
python alignment_word_focus.py cache/alignment-word
python alignment_word_embed.py cache/alignment-word
```

[Full Jev records](results/alignment_word_scores.csv) · [Weighted results and sampling intervals](results/alignment_word_audit.json) · [Paper-chunk embeddings](results/alignment_word_chunks.npz)
