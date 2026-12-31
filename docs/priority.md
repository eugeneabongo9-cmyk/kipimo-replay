# Which answers should a reviewer check first?

**A short review can uncover a reason to stop an update. It cannot clear the unreviewed cases.** Of 261 changed English responses, the first 27 ranked by falling reader margin exposed four of 13 lost answers. Random review of 27 changes would find 1.34 on average. Ranking by the original margin also found four, including two different cases.

[Open the offline explorer](replay.html) · [Study plan](../research/priority_protocol.json) · [Frozen queue digests](../research/priority_lock.json) · [Case evidence](../evidence/priority.json) · [Source checksums](../evidence/priority-manifest.json)

## A case the first screen misses

1. In **Review queue**, keep **English search** and choose **25%**. The budget covers 66 changed responses. The largest margin drops surface nine of 13 losses.
2. Click position **204**. Case 445 involves a time-sensitive question about a city office. The new retrieval returns a different passage. The reader prefers its answer by a wider margin, even though it misses the designated historical reference.
3. Click **Original margin** under the case. This moves the same case to position **60**, inside the budget. **New margin** moves it to **232**. The answer, passage and exact-match label never change when the order changes.

This case also exposes a limitation. The benchmark scores agreement with the recorded source. Current officeholders can change. Use the optional local build to inspect both highlighted passages.

## Study design

The primary test uses 1,000 English questions from the public [TyDi QA Gold Passage training set](https://aclanthology.org/2020.tacl-1.30/). This is a previously unused article sample within Kipimo. Earlier public data and pretraining may contain related content. We changed the search engine from BM25 to multilingual E5 and kept the XLM-R reader fixed. Each engine ranked the same pool of 1,000 passages and supplied one passage per question. The source hits went from 749 to 910. Exact supported answers went from 370 to 452, with 95 gains, 13 losses and 357 retained successes. All 13 losses were source misses. An unjudged passage might still support a plausible answer.

The separate [Kiswahili replay](reader.md) changes the translator, holding the selected English passage fixed. The reader returned a different trimmed span 237 times. This retrospective comparison reuses the 295 AfriQA questions already inspected in previous work. Its six losses are all span changes on the designated passage. Thirty references are absent from their designated passages. We keep the entire denominator.

The [sampling and ranking protocol](../research/priority_protocol.json) was fixed at local commit `edbc095` before inference. We ordered English training rows by a deterministic digest and used the first 1,000 eligible rows. The selection step reads the ID, article title, question and passage. We screened against the 2,889 earlier TyDi QA questions, both wordings of 295 archived questions, both forms of 391 development questions and earlier selections. A repeated normalized title, question or passage, or a question word-set Jaccard similarity of at least 0.8, rules out a candidate. An independent check uses a word index and exact fractions. The filter cannot exclude all semantic duplicates.

Only seven other Kiswahili article groups remained in the exploratory eligibility check. That was inadequate for a comparable new sample. The English study changes both dataset and intervention relative to the Kiswahili study. Differences between their results cannot be attributed to language.

The [inference code](../research/priority_run.py) generated both predictions and all three orderings before the new English answers were opened. Commit `e99160b` recorded the raw file and queue digests. AfriQA has gaps in its IDs. The audit checks the original IDs against the archived study and maps them to zero-based file positions for queue exports. A preliminary identity check incorrectly assumed consecutive AfriQA IDs and stopped before the new reference join. Correcting the mapping preserved every prediction and the frozen queue digest.

## What goes into the ranking?

A response changes if either its source digest or its text after edge trimming differs. With fixed references, an identical response cannot change its exact score. We retain unchanged cases in all full-cohort totals. A human may still find errors shared by both systems.

A reader scores every legal pair of span endpoints. Its margin is the difference between the two highest scores. Distinct endpoints can yield the same text. The [feature extractor](../research/selective_run.py) limits input to 384 tokens and spans to 32 subwords. Each arm's margin is rounded to integer millionths. All methods break ties by ascending queue ID.

| Order | Cases seen first | Assumption being tested |
| --- | --- | --- |
| Largest margin drop | Largest old margin minus new margin | A change in reader preference might signal damage |
| Strongest original answer | Highest old margin | An old answer with a clear preference might have been worth keeping |
| Weakest new answer | Lowest new margin | Ambiguity under the new system might expose a mistake |

The ranking function accepts no answer text, correctness labels or reference keys. It only receives the local ID, two margins and a change type. These margins are uncalibrated. They do not estimate the probability that an answer is correct.

## Results by review budget

Each budget rounds up from the share of **changed responses**. The table counts known losses that would appear in the queue. No human detection rate was measured.

| Study and budget | Reviews | Margin drop | Original strongest | New weakest | Random mean · central 95% |
| --- | ---: | ---: | ---: | ---: | ---: |
| English search · 10% | 27 | 4/13 | 4/13 | 0/13 | 1.34 · 0 to 4 |
| English search · 25% | 66 | 9/13 | 10/13 | 2/13 | 3.29 · 1 to 6 |
| English search · 50% | 131 | 11/13 | 12/13 | 8/13 | 6.52 · 3 to 10 |
| English search · 100% | 261 | 13/13 | 13/13 | 13/13 | 13 · 13 to 13 |
| Kiswahili reader · 10% | 24 | 2/6 | 2/6 | 0/6 | 0.61 · 0 to 2 |
| Kiswahili reader · 25% | 60 | 2/6 | 3/6 | 0/6 | 1.52 · 0 to 4 |
| Kiswahili reader · 50% | 119 | 2/6 | 4/6 | 3/6 | 3.01 · 1 to 5 |
| Kiswahili reader · 100% | 237 | 6/6 | 6/6 | 6/6 | 6 · 6 to 6 |

The primary comparison exceeded the random mean. **Four falls inside the random range.** It also tied the simpler original-margin rule at the preselected 10% budget. With 27 reviews, margin drop found cases 633, 832, 451 and 279. The original-margin queue found 633, 470, 431 and 832. The two orders agree on just two of the four. At half the Kiswahili changes, the margin-drop queue still found only two of six losses.

The last observed English loss appeared at positions 204, 162 and 232, respectively. The last Kiswahili loss appeared at 192, 233 and 191. These positions are known only after complete scoring. They are unsafe as future stopping rules.

The comparison assumes a uniform sample without replacement among changed cases. For N changes, L lost answers and b reviews, the mean is bL/N. The [exact calculation](../research/priority.py) counts combinations for each feasible number of losses and uses the 2.5th and 97.5th percentiles. The shaded band is pointwise, conditional on this finite queue. It gives no uncertainty bounds for a different dataset. The tests enumerate every subset for populations of up to eight cases.

## How the literature informed the implementation

- [Xie et al., ACL 2021](https://aclanthology.org/2021.acl-long.515/) measure individual regressions during NLP updates. Kipimo keeps each loss visible even when the aggregate rises.
- [DeepGini, ISSTA 2020](https://arxiv.org/abs/1903.00661) motivates ordering costly tests. The [ISSTA 2022 replication](https://conf.researchr.org/details/issta-2022/issta-2022-technical-papers/14/Simple-Techniques-Work-Surprisingly-Well-for-Neural-Network-Test-Prioritization-and-A) motivates keeping simple comparisons alongside the proposed score. This experiment uses extractive-reader margins, a different signal from the classifiers in those papers.
- [Kamath, Jia and Liang, ACL 2020](https://aclanthology.org/2020.acl-main.503/) describe uncertainty under distribution shift. Here a large margin can accompany a wrong citation. We provide ranking information without turning a score into a release guarantee.
- [RiskBlend, 2026 preprint](https://arxiv.org/abs/2608.27704) explores combining several model-change signals in classification. A future study could compare a predeclared combination of passage agreement and margins against the single-margin control. We did not fit a combination on these results or reproduce that paper.

## Reproduce the checks

Run from the project root with standard Python and SQLite.

```sh
python3 -m kipimo demo
python3 -m research.priority
python3 -m research.priority --rank examples/signals.json
python3 -m research.priority --gate search
```

The example prints `[101, 104, 103]`. The last command exits 2 because 13 correct answers were lost. The reader gate likewise exits 2. Choose **Export queue JSON** in the report. Run `python3 -m research.priority --review` followed by the download path. The verifier reconstructs the entire ordered prefix and returns the decision for the whole study. A handoff from **Weakest new answer** at 10% shows zero losses while its verifier still blocks all 13. Altered IDs or reordered rows return 3. Audit success returns 0. A zero-loss update would stay on hold with code 4.

**Use a new batch.** Copy [the four-row example](../examples/signals.json) and supply a list of unique integer IDs and nonnegative integer margins in millionths. Set `change` to `same`, `answer`, `source` or `both` using the two outputs. Use `--mode old` or `--mode new` to compare with the default `drop`. The 2 MB input cap and strict schema apply to the CLI. A custom batch returns ordered IDs only. It has no trusted labels and cannot receive a release verdict.

**Optional raw run.** Complete the [reader setup](reader.md#rebuild-from-the-models) first, then use `make priority-study PYTHON=python`. The [raw audit](../research/priority_audit.py) checks both digests before loading training references. [SQLite](../research/priority.sql) independently slices both answers, checks citations and resolves change types. The compact verifier rebuilds all six queues and counts cumulative losses in SQL. Open `build/priority/local.html` to view private paired passages. Keep all files in that directory local.

| CPU measurement | First run | Clean repeat |
| --- | ---: | ---: |
| Setup and English search | 12.616 s | 11.885 s |
| English extraction, 1,261 calls | 24.898 s | 23.843 s |
| Kiswahili study extraction, 590 calls | 16.235 s | 15.421 s |
| Timed total including output | 53.762 s | 51.163 s |
| Linux peak process memory | 1,155,120 KiB | 1,157,936 KiB |

A case with identical reader inputs required one call. The 1,851 calls produced 2,590 decisions. Both runs used the same CPU host, pinned assets and two reader workers with two ONNX threads per session. The second used an isolated directory and a different Python hash seed. Raw predictions, ordered queues and compact outcomes matched byte for byte. The timed interval excludes screening, v6 translation, label scoring and browser rendering. It does not estimate live service latency.

**Decision.** Block both blanket replacements. Use the rankings to prioritize inspection. Keep the full-cohort check independent. Further work needs fresh data, a planned sample of the unreviewed remainder, independent bilingual judgments, and measured workload limits. Retire these cases for confirmation of subsequent changes.
