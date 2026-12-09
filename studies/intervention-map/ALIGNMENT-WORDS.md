# What do AI papers that use alignment language actually study?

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
