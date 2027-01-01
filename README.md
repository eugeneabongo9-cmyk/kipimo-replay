# Kipimo Replay

Kipimo finds questions an AI update starts getting wrong. It replays search and reading separately, compares the cited passages, and helps reviewers decide which changed answers to inspect first. The offline demo includes English and Kiswahili.

[Interactive report](docs/replay.html) · [Private review guide](docs/review-audit.md) · [Review study](docs/priority.md) · [Reader study](docs/reader.md) · [Reproduce](docs/reproduce.md) · [Data and models](docs/data.md) · [Status](docs/progress.md)

## Start here

Open the downloaded `docs/replay.html` file in a browser. To rebuild it from source, run the command below in the project root with Python 3.10+ and SQLite. Open `build/replay.html`. The offline demo needs no model files, keys or network access.

```sh
python3 -m kipimo demo
```

### How many changes do you need to check?

Open **Audit planner**. In the Kiswahili replay, the first 24 priority checks found two losses. Following the same ranking for another 96 checks found **none of the remaining four**. A uniform random sample of 96 from the remaining 213 changes had a **91.1% chance** of finding at least one. In the English replay, continuing the ranking found seven more against a random expectation of 4.04. These are historical counts and exact sampling calculations. No human judgments were collected.

Choose **My batch** to estimate review hours and the 95% upper bound on missed losses after a clean sample. For several languages at once, use a CSV of group aliases, numeric case IDs and priority flags. The offline form leaves conversations in your existing review system.

```sh
mkdir -p build
python3 -m kipimo.review from-csv examples/review.csv --batch support-trial --limit 1 > build/frame.json
python3 -m kipimo.review plan build/frame.json build/round-01
```

Keep the printed fingerprint separately. Open `build/round-01/review.html` and follow the [review and verification guide](docs/review-audit.md). The [24 comparisons](evidence/review-audit.json) reproduce with `python3 -m research.review_audit`. Any observed loss blocks the update. A clean sample stays on hold.

### A higher score hid 13 lost answers

On 1,000 previously unused public English questions, changing search from BM25 to E5 raised supported answers from **370 to 452**. E5 gained 95 and lost 13. All 13 losses came from retrieving the wrong passage. In a separate Kiswahili replay, a translator switch lost six exact answers even though the same passage was still available.

| Full cohort | Correct before | Correct after | Changed responses | Gains | Losses | Replacement |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| English search · BM25 to E5 | 370/1,000 | 452/1,000 | 261 | 95 | 13 | BLOCK |
| Kiswahili reader · OPUS to NLLB | 40/295 | 103/295 | 237 | 69 | 6 | BLOCK |

These experiments differ in task, source language and corpus. Neither supports a live release. The Kiswahili replay scores English extraction on previously inspected questions.

### Try one decision in three minutes

1. In **Review queue**, select **English search** and **25%**. With 66 reviews, the largest margin drops surface nine of the 13 known losses. The strongest original answers surface ten.
2. Click **204**. Case 445 is outside the budget. Select **Original margin** beneath the case. Its position becomes **60**. The new reader preferred a wrong answer by a wider margin than the original reader preferred the right one.
3. Select **10%** and **Weakest new answer**. None of the 27 changes in view is a lost answer. Export the queue, then run `python3 -m research.priority --review` followed by its path. The verifier still returns **BLOCK** for all 13 losses.

**Why compare three orders?** Before opening the new English references, we fixed the study plan, predictions and queue order. The first 27 margin-drop reviews found four losses, compared with 1.34 expected at random. Four is inside the central random range of zero to four. The original-margin order tied on count and captured two different cases. [Read the evidence and limitations](docs/priority.md).

### Rank your own changes

```sh
python3 -m research.priority --rank examples/signals.json
```

The small example returns `[101, 104, 103]`. Replace the entries with your [unlabelled scores and change categories](docs/priority.md#reproduce-the-checks). To evaluate your own answers with labels, use the [four-way comparison](#compare-your-own-cases).

### Check the reader separately

In **Reader lab**, open **Four earlier losses** and choose **Case 275**. NLLB plus the original question recovers all four previously lost Kiswahili cases. That combination still loses ten answers compared with OPUS. A separate translation check on 391 development questions shows where automatic wording improved. The [study](docs/reader.md) includes methods and instructions for two blinded reviewers. No human votes have been collected.

## Previous experiments

The [AfriQA search experiment](docs/afriqa.md) tested where to translate. In **Translation study**, choose **Both stages** and case 69. A question about languages turned into one about wars. Switching search back to Kiswahili restored the correct English source. The [reader study](docs/reader.md) then held that search fixed while replacing the translator.

## When should AI stay silent?

Open the **Answer or abstain** tab in the [offline report](docs/replay.html). Select **Kiswahili** and switch from E5 to BM25. Keep the pilot threshold fixed. With the supporting passage removed, unsupported answers fall from **48 to 21**. With it present, correct answers also fall from **28 to 21**. Move **Missing share** to explore which tradeoff matters in your scenario.

| Pilot on 150 English and Kiswahili questions, tested twice | Correct with source / 150 | Unsupported without source / 150 | Correct decisions / 300 |
| --- | ---: | ---: | ---: |
| Keyword search (BM25) with the confidence rule | 52 | 33 | 169 |
| Semantic search (E5) with the same rule | 60 | 85 | 125 |

**Live decision · HOLD.** The source removals are controlled. The first rule changed no decisions. A separately locked pilot reduced unsupported answers but still made frequent errors. Read the [study, intervals and limitations](docs/confidence.md) or run `python3 -m research.pilot` to check both evidence files offline.

**A higher score can hide a regression.** In a separate replay of 939 public questions with XLM-R fixed, E5 gained 61 correct answers and lost eight that BM25 got right. Choose **Field trials** to inspect the individual upgrade paths. The [command-line comparison](#compare-your-own-cases) can block even a single lost case.

## Try a trip

[![A question about the next departure returns a different service day when the cutoff moves by 30 seconds.](docs/service.svg)](docs/replay.html)

Open the [self-contained playground](docs/replay.html) locally. Choose **Try a trip**, select **Kiswahili**, choose **After midnight**, or enter either of these questions with the matching language selected.

- **English** · Next bus on route 26 from stop 507 after 17:02?
- **Kiswahili** · Njia 26 kituo 507 baada ya 17:02?

Both questions find trip 7403. Change the cutoff to 17:02:30 and the highlighted departure moves to the following day. Choose **Tied times** to see the lookup refuse an ambiguous result. The demo uses eight fictional trips and supports 22 question forms.

| New check | Observed result |
| --- | --- |
| Archived departures across 147 routes | **5,696/5,696** controlled outcomes correct, up from 4,272 with the original guard |
| Time boundaries checked against independent SQL | 75,924 matches, including 2,658 next-day answers and 44 ties |
| Browser and Python parity | 440 offline cases and all 5,696 archive cases matched |
| Rebuild the learned ranker | 2,384 training pairs, all seven weights within 3.4 × 10⁻¹⁶ of the originals |

[Read the service-day experiment](docs/service-day.md) · [Rebuild the weights offline](research/training_replay.py) · [Inspect the evidence](evidence/service-day.json)

**Release scope** · The expanded lookup passed the historical trial. Live approval remains open. The trial measures two languages within a controlled grammar, with scheduled departures and no passenger traffic.

## How the original release failed

**A valid citation can answer the wrong question.** Across 128 MBTA bus routes, the frozen ranker followed a conflicting trip ID in all 1,000 conflict tests. The citation existed, but it described a different trip. A guarded lookup cross-checks the question, metadata, service day and stop before quoting a time.

| Test | Frozen reranker | Two-tool agent | Guarded lookup |
| --- | ---: | ---: | ---: |
| Correct answers on clean inputs | 1,000 | 1,000 | 1,000 |
| Correct answers without a metadata trip ID | 1,000 | 0 | 1,000 |
| Correct refusals on conflicting IDs | 0 | 0 | 1,000 |
| Correct refusals on stale snapshot dates | 0 | 0 | 1,000 |
| Release decision | **BLOCK** | **BLOCK** | **HOLD** |

These are **4,000 templated challenges** on 500 matched pairs of archived trips. Each row includes 500 English and 500 Kiswahili requests. The original guarded lookup passed this bounded test with two exact question patterns. Its behavior on fresh rider language and live feeds remains unverified.

A second study used **939 human-annotated questions** from TyDi QA. Switching from BM25 and FLAN-T5 to multilingual E5 and XLM-R raised supported exact answers from 97 to 220 in English and from 1 to 197 in Kiswahili. The new system also lost **18 previously correct English answers**. Inspect [all four combinations, uncertainty and limitations](docs/field-trials.md).

## Compare search and reading separately

Open `build/replay.html` and choose **Field trials**. Change the language or trip metadata and compare all three policies. For a smaller example, return to **Trace replay**. Inspect **SW-02**. Both routes share a name. The changed tokenizer drops single digits, so route 2 loses its distinguishing term. The reader returns 06:10 from the wrong timetable. Choose **Repair** to restore the correct 06:40 citation. Then inspect **EN-08**, where both readers confuse boarding with departure.

![The candidate passes more questions overall and loses two Kiswahili answers. The reader-only change ties the full repair.](docs/review.svg)

**Fixture decision** · Retain the existing tokenizer and change only the reader. It matches the repaired pair on the original 16 questions. A separate [640-case ablation](evidence/tokenization.json) also shows why single-letter identifiers matter.

## What the experiments found

| Experiment | Observed result | Interpretation |
| --- | --- | --- |
| Controlled bilingual QA | Learned ranker and reader 638/640, direct route lookup 640/640 | Prefer lookup when line, route and revision fields are available |
| Retrieval on answerable synthetic questions | The supervised reranker selected the correct passage first on 479/480 cases | Structured features are highly informative. Templates repeat across splits |
| FLAN-T5 small on the original search results | Minimal prompt 5/16, constrained prompt 1/16 | Strict output instructions did not improve this small model under the exact scoring rule |
| MIRACL Swahili | 482 dev queries over 131,924 passages, nDCG@10 of 0.4246 | Public retrieval benchmark, independent of the synthetic QA study |
| MIRACL English | 799 dev queries over the first 500,000 passages | Only 145 questions have a known relevant passage in that shard. This is a coverage stress test |
| C++ and Python | Identical ranked top-20 IDs for all 1,281 public queries | Native accumulation reduces query time on this CPU. [See timings and limits](docs/results.md) |

The [historical synthetic study](evidence/study.json) returned HOLD. Fresh training scored 636/640 on one host and reproduced the published 638/640 on another. The [training replay](docs/service-day.md#where-training-can-diverge) checks inputs, vectors, negatives, features and weights separately. The [first archive study](evidence/field.json) uses the original frozen weights.

## Architecture

```mermaid
flowchart TD
    Q["Paired questions and corpus versions"] --> B["BM25 inverted index"]
    Q --> D["Multilingual E5 encoder"]
    B --> R["Fusion and learned reranking"]
    D --> R
    B --> F["Baseline retrieval"]
    F --> X["Four-way replay"]
    R --> X
    X --> G["Evidence and answer checks"]
    X --> T["Bounded revision agent"]
    T --> G
    G --> A["Independent SQL audit"]
    G --> U["Paired family intervals"]
    A --> V["Decision and trace explorer"]
    U --> V
```

The systems use **Python** for evaluation and training, **C++17** for native ranking, **SQL** for independent score reconstruction, and **TypeScript** for the offline trace explorer. The model experiments use pinned CPU ONNX artifacts. The browser makes no network requests.

## Compare your own cases

Export a trace from the report or follow the [case format](examples/candidate.json). Run `python3 -m kipimo.compare examples/candidate.json` to isolate the loss. The example deliberately returns exit code 2. The [repaired example](examples/repair.json) returns 0. Supply several JSON files for the same candidate to get counts and interaction effects by language. The two cases below have equal gains and losses. The default reports `MASKED_LOSS` and exits 0. Strict mode exits 2.

```sh
python3 -m kipimo.compare --fail-on-loss examples/candidate.json examples/gain.json
```

## Verify the claims

[The v7 merge passed hosted checks](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions/runs/53036214043). Check the latest branch run under [Actions](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions). The commands below run the offline checks in your checkout.

```sh
python3 tools/verify.py
python3 -m research.training_replay
make native
python3 -m tools.native_check
```

The verifier runs 225 tests plus positive, negative and malformed controls. It repeats the checks from an isolated source copy with a different hash seed, compares output bytes and writes `build/verification.json`. The training command fits the scalar optimizer from frozen feature differences. The native check runs 200 randomized comparisons. CI also rebuilds the TypeScript and checks the published HTML against the generated output.

| Gate command | Exit | Expected behavior |
| --- | ---: | --- |
| `python3 -m kipimo gate candidate` | 2 | Refuse the seeded regression |
| `python3 -m kipimo gate repair` | 0 | Accept the repaired control |
| `python3 -m kipimo.audit candidate build/candidate.json` | 0 | Independently confirm the rejection |
| `python3 -m research.field_report --gate ranker` | 2 | Block the frozen ranker on verified critical errors |
| `python3 -m research.field_report --gate guard` | 4 | Keep the narrow lookup offline pending external review |
| `python3 -m research.afriqa --gate 01` | 2 | Block four lost answers under reader-only machine translation |
| `python3 -m research.repair --gate 10` | 2 | Reject the six lost OPUS answers |
| `python3 -m research.priority --gate search` | 2 | Reject the 13 lost BM25 answers |
| `python3 -m research.priority --review build/reordered.json` | 3 | Reject reordered IDs after running the verifier |
| Audit with a missing trial | 3 | Reject incomplete evidence |

The tests can pass while the candidate is correctly rejected. [Run the full research track](docs/reproduce.md) for model training, calibration, a paired bootstrap, public datasets and independent audit.

## Source map

- [Private review](kipimo/review.py), [offline form](kipimo/review.html), [independent design check](research/review_audit.py) and [audit planner](explorer/planner.ts)
- [Review order](research/priority.py), [blind inference](research/priority_run.py), [independent audit](research/priority_audit.py), [SQL evidence](research/priority.sql) and [review explorer](explorer/priority.ts)
- [Reader inference](research/repair_run.py), [score audit](research/repair_audit.py), [paired analysis](research/repair.py) and [independent ballots](research/reader_review.py)
- [AfriQA inference](research/afriqa_run.py), [SQL span audit](research/afriqa.sql), [paired decisions](research/afriqa.py), [translation explorer](explorer/translation.ts) and [export verifier](research/afriqa_review.py)
- [Confidence model](research/selective_fit.py), [independent audit](research/selective_audit.py), [pilot](research/pilot.py) and [offline explorer](explorer/confidence.ts)
- [Time-aware lookup](kipimo/service.py), [TypeScript resolver](explorer/service.ts), [archive audit](research/service_audit.py) and [boundary sweep](research/boundaries.py)
- [External QA](research/field_qa.py), [GTFS replay](research/field_transit.py), [independent reconstruction](research/field_audit.py) and [blinded review](research/review.py)
- [Offline replay](kipimo/replay.py) and [SQL audit](kipimo/audit.sql)
- [Retrieval](research/retrieval.py), [C++ ranking](native/topk.cpp), [ONNX inference](research/models.py) and [pairwise training](research/ranking.py)
- [Tool-use policy](research/agent.py), [bounded execution](research/batch.py) and [study decision rules](research/decision.py)
- [Typed explorer](explorer/index.ts), [evidence manifest](evidence/manifest.json) and [CI checks](.github/workflows/controls.yml)
- [Design and references](docs/research.md), [evaluation protocol](docs/protocol.md) and [limitations](docs/progress.md)
