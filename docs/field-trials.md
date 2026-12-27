# Release investigation · A citation for the wrong trip

**Decision.** Block the frozen timetable reranker and the two-tool revision agent for the tested interface. Use the new guarded lookup for offline experiments. The evidence supports a release veto. It leaves open whether a new system can handle naturally worded rider questions in live service.

[Protocol frozen before scoring](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/2724ee2350aa709fb415a05658570d17c5d84ab6) · [Evidence](../evidence/field.json) · [Source digests](../evidence/field-manifest.json) · [Reproduction](#reproduction)

## The failure

Two scheduled buses begin on the same route at the same stop. The question identifies the first trip, but the request metadata identifies the second. Search can retrieve both. The [learned weights](../evidence/ranker.json) strongly reward matching the structured ID. The [revision agent](../research/agent.py) treats any search hit as permission to look up that ID. Both can produce a perfectly copied time for a different trip.

On this interface the previous route token carries the trip ID, the line field carries MBTA, and the text retains the physical route and stop. The legacy interface cannot represent the snapshot date. The stale test deliberately passes a previous-day date to the adapter while keeping the passage contents fixed. It tests rejection at the system boundary, **not** detection of changed times in a second historical feed.

### Archived bus departures

The sample uses the [MBTA archive](https://github.com/mbta/gtfs-documentation/blob/master/reference/gtfs-archive.md) dated 25 September 2025. We selected scheduled service on Monday 29 September using calendar exceptions, regular origin pickup, numeric bus identifiers and minute-aligned departures before 24:00. The snapshot contained 11,905 eligible trip origins. Within route and stop we paired distinct trips with different departure times. Hash ordering selected 500 pairs across 128 routes and 145 origin stops.

Every row below has 500 English and 500 Kiswahili requests. A correct answer requires the exact time, origin and source span. A conflict or stale date requires an explicit refusal. Passing an empty ID to the legacy agent yields an invalid request, counted as a miss.

| Condition | Correct action | Reranker | Agent | Guard |
| --- | --- | ---: | ---: | ---: |
| Clean | Quote the target departure | 1,000 | 1,000 | 1,000 |
| Missing ID | Recover the ID from the question | 1,000 | 0 | 1,000 |
| Swapped ID | Abstain | 0 | 0 | 1,000 |
| Stale date | Abstain | 0 | 0 | 1,000 |
| **Critical errors** | **Lower is better** | **2,000** | **2,000** | **0** |

An independent [SQLite reconstruction](../research/field_audit.py) joined schedules, selected origins using window functions, recreated the matched pairs and validated each request, citation and outcome. All 1,000 conflicting requests produced the wrong source in each legacy system. Every stale request received a quote. The two repeated prediction logs matched. The [frozen policy](../research/field_protocol.json) blocks a system after one verified critical failure.

**Interpretation.** The four conditions are deliberately balanced stress tests. The 4,000 requests reuse trips and two question templates. They provide no estimate of passenger error prevalence. The guard requires the exact supported grammar, cross-checks route, stop and trip with the indexed record, and rejects stale dates, conflicting IDs, duplicate JSON keys and unsupported requests. It cannot detect a falsely dated feed or serve a free-form rider conversation. The archive represents scheduled departures, without delays, cancellations or after-midnight service.

### Local resource check

| Four-worker round | Requests | p50 ms | p95 ms | p99 ms | Requests/s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 4,000 | 0.018 | 0.142 | 1.118 | 8,786 |
| 2 | 4,000 | 0.015 | 0.105 | 0.618 | 14,442 |
| 3 | 4,000 | 0.019 | 0.171 | 1.954 | 6,803 |

All 12,000 responses matched their expected replay outputs. Linux x86-64, AMD EPYC 7763, Python 3.12.16, CPU only. Initial feed validation and construction took 9.19 seconds. Peak RSS for the full transit process including neural inference was 612,648 KiB. Warm worker latency covers JSON input, lookup and JSON output. Throughput includes thread scheduling. Worker latency excludes queueing, transport and network services. These results clear the local diagnostic ceiling of 250 ms. They cannot clear a production latency budget.

## Independent bilingual answer labels

[Google Research TyDi QA](https://github.com/google-research-datasets/tydiqa) supplies human questions and reference answers. We evaluated **every English and Swahili Gold Passage validation case** in the pinned dataset. These are different questions in the two languages. There is no cross-language pairing. The study uses a separate open-domain QA pipeline. It cannot certify the transit templates.

We pooled the distinct contexts within each language and hid the target context, article title and answers from retrieval. BM25 and multilingual E5 searched those same pools. Each reader received only the highest-ranked passage. A success needs both the designated passage and an exact human answer after trimming boundary whitespace. This custom retrieval-plus-reading task differs from the official GoldP evaluation, where the passage is given.

| Search and reader | English · 440 | Kiswahili · 499 |
| --- | ---: | ---: |
| 00 · BM25 and FLAN-T5 | 97 | 1 |
| 10 · E5 and FLAN-T5 | 102 | 1 |
| 01 · BM25 and XLM-R | 199 | 165 |
| 11 · E5 and XLM-R | **220** | **197** |
| Newly correct / newly incorrect, 11 vs 00 | 141 / 18 | 196 / 0 |

**Reader change.** At fixed BM25, the extractive reader added 102 English and 164 Kiswahili successes. With that reader, E5 added another 21 and 32. The joint interactions were +16 and +32. E5 retrieved the designated source first for 412 English and 382 Kiswahili questions. The final system still missed 220 and 302 exact answers. A retrieved passage by itself is weak evidence of answer correctness.

**Reader limits.** The original greedy FLAN-T5 reader keeps its 256-token input and 12-token output limits and English prompt. Outputs without literal support fail. XLM-R uses the first 384 tokens including the question and chooses a contiguous span of up to 32 subwords, maximizing start plus end logits. It has no null threshold for this answerable set. These changes include architecture, decoding and token budgets. They do not isolate a causal effect of architecture alone. Public benchmark exposure during pretraining cannot be excluded.

**Source integrity.** Some supplied character offsets failed to reproduce any listed reference at that offset, on 6 English and 104 Kiswahili records. Every record had at least one verbatim reference in its context. We retained all records and checked predicted Unicode spans against the original text and the human answer strings. We did not assume the cause of the offset discrepancies.

| 11 minus 00, percentage points | Article titles | Estimate | Adjusted interval |
| --- | ---: | ---: | ---: |
| English | 410 | +28.13 | +22.20 to +34.02 |
| Kiswahili | 274 | +38.45 | +32.81 to +44.20 |

We averaged paired success differences within article title, then weighted titles equally. The equal-language mean is +33.29 points. Resampling whole titles 10,000 times with seed 173 gives descriptive percentile intervals with a Bonferroni adjustment across the two language comparisons. Article titles remain a proxy for dependence. The intervals do not measure deployment power. For offline recounting, each string in `qa.<language>.articles` represents one title. A hexadecimal digit per question stores four binary scores in order 00, 01, 10, 11, most significant first. No passage text or user queries are committed.

## Reproduction

The offline verifier rechecks the source hashes, four-cell counts, intervals and release outcomes. It requires only the Python standard library and SQLite.

```sh
python3 tools/verify.py
python3 -m research.field_report
python3 -m research.field_report --gate ranker  # expected exit 2
python3 -m research.field_report --gate guard   # expected exit 4
```

For original inference, review [the asset notes](data.md) first. The full field profile downloads roughly 551 MB including the existing E5 and FLAN-T5 files. Use a clean checkout on Linux with Python 3.12.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-field.txt
export OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -m research.assets mbta tydi xlm e5 t5 --fetch
make field PYTHON=python
python -m tools.check_field
```

The final command independently scores the raw logs, compares event digests with the published run, checks reversed QA ordering, and challenges the audit with missing, altered and duplicate observations. A different model result fails this comparison even if aggregate totals tie. Keep the old evidence for investigation. Timing differences are expected. Input digests detect changes within a trusted checkout. They cannot authenticate an untrusted repository owner.

For a local JSON-lines session, only the verified MBTA archive is needed. This command exercises a historical request. The resolver reads standard input and opens no network port.

```sh
python3 -m research.assets mbta --fetch
python3 -m research.field_transit --serve <<'END'
{"language":"en","question":"When does MBTA trip 72093450 on route 26 leave stop 507?","service_date":"20250929","snapshot_date":"20250929","trip":"72093451"}
END
```

The result should be `abstain` with reason `trip_conflict`. Use `null` as the trip field to recover the ID from the supported text. A missing field is a schema error.

### Replaying versus retraining

The original 638/640 study is preserved. Retraining on the current CPU produced a different hard-negative manifest and different weights. The new training run got 320/320 English and 316/320 Kiswahili for 636/640. Its pair-file SHA-256 was `30a632abfe5f216fd529ebb129b87271165d7e5009ddf79ba19e4086406bd036`. We have not isolated the cause of this drift. The archive trial bypasses retraining and pins the [previously published weights](../evidence/ranker.json). Use clean vector caches when checking hardware portability.

## Independent review for the next candidate

The current public benchmark and archive challenge are retired for confirmation. A [separate workflow](../research/review.py) reserves 240 unused trip IDs, at most one per route and origin. This is a collection frame, without human votes. Correlations within routes and reuse of the agency still need a power analysis. A workflow cannot verify someone's identity or fluency by itself.

1. Run `python3 -m research.review reserve` with the pinned archive. A bilingual author writes fresh, natural, equivalent questions in the two blank columns of `build/review/author.csv`. Preserve all source fields. Keep the files private.
2. Run `python3 -m research.review blind`. Two separately verified fluent reviewers work independently on differently ordered files. Neither sees model predictions or the other review. They check that each question asks for the listed departure, preserves the same meaning and sounds natural. Use `equivalent`, `different`, `ambiguous` or `unnatural`.
3. Run `python3 -m research.review compare rev_a=build/review/first.csv rev_b=build/review/second.csv`. This checks packet identity, completeness and distinct reviewer codes, then reports raw agreement and Cohen’s kappa. An undefined kappa stays null. Exit 3 signals invalid evidence. Exit 4 means disagreement or required revision.
4. For disputes, a third fluent reviewer labels only `adjudicate.csv`. Append `rev_c=build/review/adjudicate.csv` to the comparison command. Preserve the report and supersede deficient cases in a newly versioned collection. Never turn a language-quality vote into an automatic release.

Before approving a new candidate, freeze a separate powered, representative evaluation that includes unsupported requests and ambiguous cases, measure end-to-end traffic under an authorized shadow deployment, and rerun the independent checks. No human vote or live deployment is claimed here.
