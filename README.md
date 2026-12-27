# Kipimo Replay

[![Kipimo controls](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions/workflows/controls.yml/badge.svg)](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions/workflows/controls.yml)

**Which change broke the answer?** Replay a multilingual search and answer pipeline with each component swapped independently. Inspect the evidence, reproduce the regression and check whether a simpler fix works just as well.

[Download the interactive report](https://github.com/eugeneabongo9-cmyk/kipimo-replay/raw/refs/heads/main/docs/replay.html) · [Release investigation](docs/field-trials.md) · [Experiment results](docs/results.md) · [Data and model card](docs/data.md) · [Reproduction guide](docs/reproduce.md)

![The candidate passes more questions overall and loses two Kiswahili answers. The reader-only change ties the full repair.](docs/review.svg)

## Latest release investigation

**A valid citation can answer the wrong question.** Across 128 MBTA bus routes, the frozen ranker followed a conflicting trip ID in all 1,000 conflict tests. The citation existed, but it described a different trip. A guarded lookup cross-checks the question, metadata, service day and stop before quoting a time.

| Test | Frozen reranker | Two-tool agent | Guarded lookup |
| --- | ---: | ---: | ---: |
| Correct answers on clean inputs | 1,000 | 1,000 | 1,000 |
| Correct answers without a metadata trip ID | 1,000 | 0 | 1,000 |
| Correct refusals on conflicting IDs | 0 | 0 | 1,000 |
| Correct refusals on stale snapshot dates | 0 | 0 | 1,000 |
| Release decision | **BLOCK** | **BLOCK** | **HOLD** |

These are **4,000 templated challenges** on 500 matched pairs of archived trips. Each row includes 500 English and 500 Kiswahili requests. The guarded lookup passed this bounded test. It recognizes two exact question patterns. Its behavior on fresh rider language and live feeds remains unverified.

A second study used **939 human-annotated questions** from TyDi QA. Switching from BM25 and FLAN-T5 to multilingual E5 and XLM-R raised supported exact answers from 97 to 220 in English and from 1 to 197 in Kiswahili. The new system also lost **18 previously correct English answers**. Inspect [all four combinations, uncertainty and limitations](docs/field-trials.md).

## Try it in under three minutes

Open the downloaded HTML file locally, or generate it from source. The offline path needs Python 3.10+ with SQLite. It runs without model downloads or keys.

```sh
git clone https://github.com/eugeneabongo9-cmyk/kipimo-replay.git
cd kipimo-replay
python3 -m kipimo demo
```

Open `build/replay.html` and choose **Field trials**. Change the language or trip metadata and compare all three policies. For a smaller example, return to **Trace replay**. Inspect **SW-02**. Both routes share a name. The changed tokenizer drops single digits, so route 2 loses its distinguishing term. The reader returns 06:10 from the wrong timetable. Choose **Repair** to restore the correct 06:40 citation. Then inspect **EN-08**, where both readers confuse boarding with departure.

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

The [historical synthetic study](evidence/study.json) returned HOLD. Its 638/640 score belongs to that specific run. A fresh training run reached 636/640 on this machine. The new [archive study](evidence/field.json) loads the published weights directly and checks the predicted sources against a separate SQL reconstruction.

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

Export a trace from the report or follow the [case format](examples/candidate.json). Run `python3 -m kipimo.compare examples/candidate.json` to isolate the loss. The example deliberately returns exit code 2. The [repaired example](examples/repair.json) returns 0. Supply several JSON files for the same candidate to get counts and interaction effects by language.

## Verify the claims

```sh
python3 tools/verify.py
make native
python3 -m tools.native_check
```

The first command runs 91 tests plus positive, negative and malformed controls. It repeats the checks from an isolated source copy with a different hash seed, compares output bytes and writes `build/verification.json`. The native check runs 200 randomized comparisons. CI also rebuilds the TypeScript and checks the published HTML against the generated output.

| Gate command | Exit | Expected behavior |
| --- | ---: | --- |
| `python3 -m kipimo gate candidate` | 2 | Refuse the seeded regression |
| `python3 -m kipimo gate repair` | 0 | Accept the repaired control |
| `python3 -m kipimo.audit candidate build/candidate.json` | 0 | Independently confirm the rejection |
| `python3 -m research.field_report --gate ranker` | 2 | Block the frozen ranker on verified critical errors |
| `python3 -m research.field_report --gate guard` | 4 | Keep the narrow lookup offline pending external review |
| Audit with a missing trial | 3 | Reject incomplete evidence |

The tests can pass while the candidate is correctly rejected. [Run the full research track](docs/reproduce.md) for model training, calibration, a paired bootstrap, public datasets and independent audit.

## Source map

- [External QA](research/field_qa.py), [GTFS replay](research/field_transit.py), [independent reconstruction](research/field_audit.py) and [blinded review](research/review.py)
- [Offline replay](kipimo/replay.py) and [SQL audit](kipimo/audit.sql)
- [Retrieval](research/retrieval.py), [C++ ranking](native/topk.cpp), [ONNX inference](research/models.py) and [pairwise training](research/ranking.py)
- [Tool-use policy](research/agent.py), [bounded execution](research/batch.py) and [study decision rules](research/decision.py)
- [Typed explorer](explorer/index.ts), [evidence manifest](evidence/manifest.json) and [CI checks](.github/workflows/controls.yml)
- [Design and references](docs/research.md), [evaluation protocol](docs/protocol.md) and [limitations](docs/progress.md)
