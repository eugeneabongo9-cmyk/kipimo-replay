# Experiment results

**Recommendation** · If verified line, route and revision fields exist, use a direct lookup. If search is required, preserve one-character route tokens. The [subsequent archive study](field-trials.md) blocked the frozen reranker and revision agent after both followed conflicting metadata.

## What caused the original regression?

The changed tokenizer removed single-character tokens. For SW-02, the top passage changed from route 2 at 06:40 to route 1 at 06:10. Both readers correctly copied the time from the passage they received. The search change alone was sufficient to break that case. The new reader recovered four English answers elsewhere and masked two Kiswahili losses in the overall count.

| Control | English | Kiswahili | Combined |
| --- | ---: | ---: | ---: |
| Baseline | 3/8 | 8/8 | 11/16 |
| Search only | 3/8 | 6/8 | 9/16 |
| Reader only | 7/8 | 8/8 | 15/16 |
| Both changes | 7/8 | 6/8 | 13/16 |
| Keep digits and change reader | 7/8 | 8/8 | 15/16 |

The [original protocol](protocol.md) identified a confound. The original collisions all occurred in Kiswahili. A follow-up crossed each language with single-letter and single-digit identifiers in 80 synthetic families. This exploratory check used current-only timetables and scored top-ranked route identity.

| Current schedule retrieved | All tokens | Discard short tokens | Keep digits only among short tokens |
| --- | ---: | ---: | ---: |
| English · digits | 150/160 | 60/160 | 110/160 |
| Kiswahili · digits | 130/160 | 60/160 | 110/160 |
| English · letters | 150/160 | 20/160 | 50/160 |
| Kiswahili · letters | 130/160 | 20/160 | 60/160 |

Dropping short tokens hurt both languages. Keeping digits repaired the original two failures but still removed route letters. The [expanded replay](../evidence/tokenization.json) favors keeping the original tokenizer. No inference about language disparities in real transit systems follows from these synthetic questions.

## What did training add?

The model combines lexical BM25, mean-pooled int8 multilingual E5 embeddings and reciprocal rank fusion with constant 60. The top 40 lists feed a fused pool of 24 reranking candidates. Four high-ranked incorrect passages per available training positive supplied 2,384 ordered pairs. The code minimizes regularized pairwise logistic loss with full-batch gradient descent, zero initialization, step 0.5 and 250 iterations. A tie on tuning nDCG selected the largest L2 coefficient, 0.1. The features include line and route matches plus an explicit revision number. These observable fields make this task much easier than open-domain QA.

| Source ranking | English top 1 | Kiswahili top 1 | English nDCG@10 | Kiswahili nDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 120/240 | 130/240 | 0.8155 | 0.8308 |
| Multilingual E5 | 21/240 | 87/240 | 0.5300 | 0.5004 |
| Reciprocal rank fusion | 19/240 | 115/240 | 0.6403 | 0.6320 |
| Pairwise reranker | 240/240 | 239/240 | 1.0000 | 0.9958 |

[Learned weights](../evidence/ranker.json) · [Retrieval ablations](../evidence/ablation.json)

A separate end-to-end evaluation includes 160 pending or ambiguous questions as well as the 480 answerable cases. An answer must have the correct value, document and exact supporting span. Timeouts and invalid answers fail. Explicit abstention can succeed when the target is unknown.

| Run | Correct / 640 |
| --- | ---: |
| BM25 and first-clock reader | 310 |
| Learned ranking and first-clock reader | 319 |
| BM25 and constrained reader | 350 |
| Learned ranking and constrained reader | 638 |
| Bounded search and revision agent | 640 |
| Direct metadata lookup and constrained reader | 640 |

The interaction is **279 cases** (638 − 319 − 350 + 310). The constrained reader benefits from seeing the latest schedule. The two-tool agent made 1,280 calls. The direct lookup tied it without an initial search. A deterministic tool policy uses synthetic metadata. Autonomous model planning remains outside this experiment. The study did not equalize the two systems’ call counts.

## Where did a model or technique fail?

- **Prompting.** On identical original contexts, greedy FLAN-T5 small yielded 5/16 correct answers with the shorter prompt and 1/16 with stricter wording. Respectively 10 and 15 outputs failed format or passage support. The reader can also quote a supported time for the wrong route. [Prompts, outputs and source spans](../evidence/reader.json)
- **Calibration.** A separate confidence experiment used five-fold family-level out-of-fold predictions for a first-clock reader, 240 disjoint calibration cases and threshold selection on the tuning split. Platt scaling increased the evaluation Brier score from 0.00394 to 0.00875. Lower is better. At the selected 0.75 threshold, observed risk on answered cases was zero, with only 37.5% overall coverage. Always abstaining yields 25% task success. Keep calibration experimental. [Scores and reliability bins](../evidence/study.json)
- **Release evidence.** The 10,000 paired bootstrap draws resample entire families. Five Bonferroni-adjusted intervals are exploratory. Macro success rose by 51.25 percentage points, but English coverage differences had zero variance. The 80 families fall below the 200-family minimum. A separate normal-approximation power diagnostic simulates 20% discordance and cannot validate the bootstrap. The synthetic data lacks independent language review. No production end-to-end budget was measured. The synthetic study alone returned **HOLD**.

## Public benchmark and native search

The MIRACL experiment uses BM25 on title and body, Unicode case folding, distinct query terms, k1 of 1.2 and b of 0.75. It reads judgments after ranking. Missing positives remain in the denominator. A separate SQL implementation computes normalized discounted cumulative gain at ten and recall at twenty from each retrieved list. The native backend accumulates identical term contributions using contiguous arrays and a partial sort. It preserves the document-ID tie-break.

| Dataset | Dev queries | Passages | Queries with an indexed positive | nDCG@10 | Recall@20 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Swahili, full](../evidence/miracl-sw.json) | 482 | 131,924 | 482 | 0.4246 | 0.6428 |
| [English, shard 0](../evidence/miracl-en.json) | 799 | 500,000 | 145 | 0.0523 | 0.0692 |

| Same queries, top 20 | Python p50 / p95 | C++ p50 / p95 | Exact list matches |
| --- | ---: | ---: | ---: |
| [Swahili](../evidence/native-sw.json) | 77.32 / 204.60 ms | 0.71 / 1.60 ms | 482/482 |
| [English shard](../evidence/native-en.json) | 495.25 / 894.25 ms | 5.68 / 13.41 ms | 799/799 |

These are local query-only timings from sequential runs on an x86-64 Linux CPU, Python 3.12 and optimized C++17. They exclude index construction. Query order and candidate corpus are fixed. The backends ran separately on shared hardware, without repeated randomized timing blocks. Treat the timing difference as a profiling result. The exact ranking comparison is the correctness test. No GPU, serving or cross-language speed claim is implied.

[Run manifest](../evidence/manifest.json) · [Audit totals](../evidence/audit.json) · [Reproduce the experiments](reproduce.md)
