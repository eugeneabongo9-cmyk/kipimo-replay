# When should the model withhold an answer?

This investigation asks two different questions. Which correct answers disappeared after an upgrade? If the source has disappeared, can the model recognize that quoting a different passage would be a mistake?

Open the [offline report](https://github.com/eugeneabongo9-cmyk/kipimo-replay/raw/49228a1aaeb3ac4695d54211d56008bb79d82f91/docs/replay.html) locally. In **Answer or abstain**, select English or Kiswahili. Move **Minimum confidence** to see the cost of withholding. Change **Missing share** to see how the conclusion depends on an assumed rate of absent sources. The top two panels always report the measured, equally weighted conditions. The lower scenario changes only their weights. Reset restores the recorded policy for the selected study.

## A regression a net total can hide

[Research on NLP regressions](https://aclanthology.org/2021.acl-long.515/) motivates counting each previously correct answer that fails after an update. The [archived QA outcomes](../evidence/field.json) already contain enough information to measure this. The new [recount](../research/flips.py) decodes the four cells once in Python and once with bit masks in SQLite. Both counts must match.

| Change on the same validation questions | English gains / losses | Kiswahili gains / losses |
| --- | ---: | ---: |
| BM25 to E5 with FLAN-T5 | 5 / 0 | 0 / 0 |
| BM25 to E5 with XLM-R | 24 / 3 | 37 / 5 |
| FLAN-T5 to XLM-R with BM25 | 120 / 18 | 164 / 0 |
| FLAN-T5 to XLM-R with E5 | 138 / 20 | 196 / 0 |
| Both changes from the original baseline | 141 / 18 | 196 / 0 |

The combined switch lost no Kiswahili answers relative to a baseline with only **one** correct answer. That comparison says little about teams already running the stronger reader. Against their BM25 plus XLM-R baseline, the E5 change broke 5 of 165 previously correct Kiswahili answers. For the 18 English answers lost in the joint upgrade, restoring the old reader while retaining E5 recovered all 18 in this replay. This is a diagnosis. An automatic per-question rollback would require information available before scoring.

### Check your own four-cell cases

Run these commands from the repository root. The second command intentionally exits 2.

```sh
python3 -m kipimo.compare examples/candidate.json examples/gain.json
python3 -m kipimo.compare --fail-on-loss examples/candidate.json examples/gain.json
python3 -m research.flips
```

Each file carries the [v1 case format](../examples/candidate.json). The two files together show one language gaining a correct answer and losing another. The default command reports `MASKED_LOSS` but preserves the original exit policy for callers checking net language regression. The strict option also blocks individual losses. A net decline still returns 2. Malformed comparisons return 3.

The report lists lost and gained IDs, the fraction lost over all examples and the fraction lost among baseline successes. The latter is undefined if the baseline got none right. `restore_search` means that cell 01 alone rescues the answer, while `restore_reader` means 10 alone does. When either single rollback works the result is `either_rollback`. If neither works, only 00 was correct. These checks use the observed replay and do not assign a universal cause.

## Controlled source removal

[TyDi QA](https://aclanthology.org/2020.tacl-1.30/) collects questions in their original languages. The [Gold Passage task](https://github.com/google-research-datasets/tydiqa/tree/master/gold_passage_baseline) ordinarily supplies an answerable passage. Here each query instead searches a local pool. We compare the intact pool to a retrieval list with the designated source suppressed. Collection statistics stay fixed. An exact reference from that source is required when it exists. Otherwise only abstention succeeds. Another passage might contain the same fact, so this tests fidelity to a designated source. The missing fraction is a controlled intervention.

| Phase | English | Kiswahili | Purpose |
| --- | ---: | ---: | --- |
| Fit | 225 | 225 | Learn whether the frozen system's quoted span will pass |
| Scale | 225 | 225 | Fit a separate sigmoid mapping from the model logit |
| Tune | 225 | 225 | Choose a shared decision threshold with a coverage floor |
| Original challenge | 225 | 225 | Score the frozen v4 policy once |
| Follow-up pilot | 75 | 75 | Score a predeclared transfer to new, smaller pools |

Each row has its own document pool by language. The [first lock](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/759c99abdbeaf16fb9106032751abccd9963ed3e) fixes sampling and scoring. The [pilot lock](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/5318189d5fa92d3c8c90e05401f4f1a48bb00390) fixes the second rule using development scores only. Both use the public training partition to create internal held-out cohorts. These are custom comparisons, with possible prior model exposure. Retire every inspected challenge for future changes.

### Model and selection

Following [selective QA research](https://aclanthology.org/2020.acl-main.503/), learn the probability that an extracted span will pass the combined source and exact-match check. [Multilingual calibration research](https://arxiv.org/abs/2311.08669) motivates separate checks by language.

1. Use the existing BM25 and quantized multilingual E5 retrievers. Use XLM-R on the top passage. Give both policies the same extracted span. A missing retrieval produces no quote.
2. Form eight features from the retriever indicator, score, lead over runner-up, retriever agreement, span versus null logit difference, gap to the second span, log character length and summed log start/end probability. The decision model receives no gold passage, removal flag, language label, question identifier or reference answer.
3. Fit two small regularized logistic models sequentially. The first predicts support from standardized features. The second rescales its logit on disjoint articles. Both start from zero and use 500 full-batch steps, learning rate 0.2, mean binary cross-entropy and an L2 slope penalty of 0.01. The upstream retrievers and reader remain fixed. Neither model fits its own evaluation cases.
4. Quantize confidence to millionths. Select a common inclusive threshold from 0%, 5%, …, 100% maximizing paired successes on tune, retaining at least 180 of 225 intact quotes in **each** search and language group. Resolve ties toward more coverage.

### What failed on development

At 5%, the four coverage counts were 196 English BM25, 218 English E5, 179 Kiswahili BM25 and 206 Kiswahili E5. The last required answer in the Kiswahili BM25 slice made every positive grid value ineligible. The primary selector therefore chose 0%. Its comparison against always extracting has exactly zero effect. The resulting point intervals provide no evidence for promotion.

For the **separate pilot** we kept the models and 80% development requirement unchanged. The 46th smallest score is the largest inclusive threshold that can reject at most 45 of 225 in a group. Taking the minimum of these four order statistics gave **4.7228%**. This is a coverage rule in a contrived stress test, far too permissive to imply trusted answers. A smaller search pool changes retrieval difficulty. Compare each rule with its own baseline only.

## Results

### Original challenge · HOLD

The locked threshold kept every answer. With sources present, BM25 answered **100/225** English and **78/225** Kiswahili questions correctly. E5 answered **115/225** and **89/225** correctly. With sources removed, both methods gave unsupported answers on every question in both languages.

The 50% E5 control cut unsupported answers to 7 in English and 8 in Kiswahili. It also answered only 69 and 41 intact questions, with 54 and 32 correct. That coverage falls well below the study floor. Rescaling slightly worsened E5 Brier scores in both languages, from 0.1229 to 0.1243 in English and from 0.1135 to 0.1139 in Kiswahili.

### Separate pilot · HOLD

Each language has 75 different questions. A correct decision is a supported exact answer with the source present or a refusal after its removal. In each row, the last column equals the intact correct count plus 75 minus the unsupported count.

| Language | Search and rule | Intact answers / 75 | Intact correct | Unsupported after removal / 75 | Correct decisions / 150 |
| --- | --- | ---: | ---: | ---: | ---: |
| English | BM25 always | 75 | 31 | 75 | 31 |
| English | BM25 selective | 67 | 31 | 12 | **94** |
| English | E5 always | 75 | 32 | 75 | 32 |
| English | E5 selective | 73 | 32 | 37 | 70 |
| Kiswahili | BM25 always | 75 | 21 | 75 | 21 |
| Kiswahili | BM25 selective | 60 | 21 | 21 | **75** |
| Kiswahili | E5 always | 75 | 28 | 75 | 28 |
| Kiswahili | E5 selective | 72 | 28 | 48 | 55 |

**Did the rule help E5?** It avoided 65 of 150 unsupported quotes and lost no correct intact answers in this sample. The improvement was 25.3 percentage points in English (adjusted interval 18.0 to 32.7), 18.0 in Kiswahili (11.3 to 25.3) and 21.7 overall (16.7 to 27.0). E5 answered 97.3% of intact English questions (92.0 to 100%) and 96.0% of intact Kiswahili questions (89.3 to 100%). Many answers were wrong. Even a policy refusing every request would score 150/300 at this experimental mix, ahead of selective E5 at 125/300, while providing zero coverage. The 50% E5 control answered only 19 and 8 intact questions. The pilot has 75 families per language, below the predeclared minimum of 225.

**Which search method deserves further testing?** At the same threshold, E5 returned eight more correct intact answers than BM25 (60 versus 52) and 52 more unsupported quotes after removal (85 versus 33). BM25 made 169 correct decisions out of 300. The selective rule helped BM25 more than E5 by 25 decisions in English and 27 in Kiswahili. This interaction explains why a conclusion about E5 alone would be incomplete.

With equal language weights, the two selective methods have the same expected score when the fraction of missing sources is `8 / (8 + 52)`, or **13.3%**. The crossover is 3.8% in English and 20.6% in Kiswahili. Below each crossover E5 leads on that sample, while above it BM25 leads. These are exploratory calculations that assume equal value for a correct answer and a correct refusal. Keep BM25 as a baseline and measure actual source availability by language before choosing a method. No live missing-source rate has been measured.

### How to read the metrics

The four cells pair BM25 (0) or E5 (1) with unrestricted extraction (0) or the recorded selective policy (1). The primary comparison 11 minus 10 holds E5 fixed. Each article has two conditions and contributes one paired difference. The two languages are separate samples. Resample whole articles within language 10,000 times with seed 41229. Simultaneous percentile intervals allocate 5% across the two language changes, their equal-weight mean and two E5 coverage estimates. Shared pools make the intervals descriptive. Degenerate intervals cannot support approval.

For a fixed language, let **L** count correct intact answers withheld and **S** count suppressed quotes after withdrawal. With a hypothetical missing-source fraction **p**, the change per question is `(p × S − (1 − p) × L) / n`. If L + S is positive, the break-even fraction is `L / (L + S)`. This calculation values the two correct actions equally. Traffic mix, alternative valid sources and the real cost of an erroneous answer require new evidence.

The Brier score measures mean squared error for predicted support before the threshold is applied. Lower is better. The evidence records raw and scaled scores plus ten reliability bins. The error rate among quotes excludes abstentions. If every question is refused, it is undefined. Correct refusals alone cannot pass the coverage test.

### How reliable are the coverage intervals?

An additional [stress test](../research/interval_check.py) asks whether a nominal 99% interval for **one binary answer rate** contains its true value. This is the level for one of five metrics after adjustment. We can compute the ideal percentile interval without sampling noise. Given `k` answered questions among `n`, the number answered in a bootstrap sample follows a binomial distribution with parameters `n` and `k/n`. Enumerate every possible original answer count and compare the interval endpoints with a specified true rate. For comparison, invert the two [exact binomial tails](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm).

| Independent questions | Assumed answer rate | Percentile interval coverage | Exact binomial coverage |
| --- | ---: | ---: | ---: |
| 75 | 95% | 97.74% | 99.59% |
| 75 | 97% | **89.78%** | 99.81% |
| 75 | 99% | 52.93% | 99.90% |
| 225 | 97% | 96.47% | 99.54% |

At 97% and 75 questions, a sample with no refusals occurs about one time in ten. Resampling it always produces a 100% answer rate. That single event already prevents the nominal 99% interval from working as intended. An independent draw of 5,000 synthetic samples at this setting covered the truth 4,498 times using the percentile interval and 4,991 times using the exact method.

Run `python3 -m research.interval_check --verify` to reproduce [all twelve scenarios](../evidence/intervals.json), each with 5,000 simulations. These are hypothetical independent questions. They do not quantify shared-pool dependence or validate the interval for a paired success difference. We retain the originally locked analysis and HOLD decision. For a new study, specify a boundary-safe coverage method and validate it under the intended sampling design before collecting responses.

## Independent checks and reproduction

```sh
python3 -m research.selective
python3 -m research.pilot
python3 tools/verify.py
```

The standard-library path recomputes the selection from development probabilities, paired outcomes, intervals and SQL totals. A successful evidence check means that the record is internally consistent. The product decision remains separate.

The [primary bundle](../evidence/selective.json) contains the development lock, tune predictions, held-out predictions, results and raw file hashes. The [pilot bundle](../evidence/pilot.json) contains only the separate follow-up. In each row the slots are intact BM25, intact E5, withdrawn BM25 and withdrawn E5. Each slot is null for no retrieval or a triple of supported label, raw confidence and scaled confidence. Probabilities are integer millionths. Untrusted inputs never supply SQL or HTML.

For new inference, review [data terms](data.md) and use a clean Linux checkout. Allow about 461 MB for the pinned data, tokenizers and weights plus space for the virtual environment. This runs CPU inference and may take several minutes.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-field.txt
export OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1
python -m research.assets tydi e5 xlm --fetch
python -m research.selective_run fetch
make confidence PYTHON=python
```

The optional run rebuilds source rankings, scores raw Unicode spans against references in SQLite, independently checks confidence arithmetic and threshold selection, compares all policy counts and verifies the compact files byte for byte. A different host may change floating-point results. Keep changed logs for investigation. A digest checks consistency within a trusted checkout and cannot prove provenance on its own.

To exercise the rendered report with Playwright 1.62.0 and an installed Chromium, run `python3 -m tools.check_report --chromium /path/to/chromium` after generating the demo. The check runs offline. It compares the displayed values with the compact rows, exercises keyboard controls, checks narrow layouts and rescans exported cases.

## What would change the decision?

A small pilot cannot establish a production risk budget. Commission independent, naturally phrased rider questions, preserve the paired source conditions, and measure real missing-source rates under an authorized shadow workload. Compare an explicit refusal policy to a safer second-source lookup at a fixed cost. Recheck supported success and coverage by language.

For example, suppose the acceptable family-level failure probability in each language were 1%. Under independent, representative family sampling and zero failures, the one-sided [exact binomial bound](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm) with 5% divided between two languages is `1 − 0.025^(1/n)`. At 240 families it is 1.525%. At least 368 families per language would be needed under those assumptions. This is a planning example. The 240 reserved records have no completed reviews. Repeated trips from the same route could further reduce independence. Run `python3 -m research.review_size` to vary the assumptions. A separate paired-power study is still necessary.
