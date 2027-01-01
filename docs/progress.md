# Verification status

## Current decision · 1 January 2027 · Fixed review audit

**BLOCK both archived replacements. HOLD for live use.** [Kiswahili and English review designs](review-audit.md) compare equal additional work. In the Kiswahili example the next 96 ranked IDs contained zero of four remaining losses. A uniform draw of 96 had a 91.1% probability of detecting at least one. In English the next 105 included seven, compared with 4.04 expected at random. These are retrospective calculations, with no new human votes or paid trials.

**Resume** with `git status --short --branch`, `python3 tools/verify.py` and `python3 -m research.review_audit`. Open `build/replay.html`. To issue a new synthetic form once, run `python3 -m kipimo.review plan examples/review.json build/round-demo`. Save the emitted fingerprint independently. Keep that first draw. See the [handoff instructions](review-audit.md#run-a-review-with-your-own-case-ids).

The protocol was fixed before this retrospective calculation at SHA-256 `673732add806af39ebbaba2d10a523534e57584afe9c3525f4763ef3bbd7f23e`. The offline source manifest digest was `d148ca79f8039ffc74ee50e26b3fecf23ed124185f6a67886fe9402583ad2c6c`. Both local passes ran 39 checks each, including 225 tests. See `build/verification.json` for per-gate results.

| Gate | Local verification | Limit |
| --- | --- | --- |
| G0 | Rebuilt in an isolated directory and compared all tracked verification artifacts | One Linux host |
| G1 | Validated CSV and JSON inputs. Rejected duplicate keys, extra fields and wrong IDs | Source completeness depends on the custodian |
| G2 | Audited 2,590 archived predictions in SQL. Recounted all 24 designs and independently checked the probability of a miss | Existing reference labels |
| G3 | Enumerated every subset through population size ten. A disposable change from strict to inclusive cutoff failed the 19-of-20 test | One fixed checkpoint only |
| G4 | Clean, loss and incomplete reviews returned 4, 2 and 3. The v7 full-cohort veto remains active | No release approval |
| G5 | Exercised 10,000 IDs in 20 groups, rejected overflow and checked 200 native ranking comparisons | No live load measurement |
| G6 | Compared 2,212 planning calculations and 440 service responses with TypeScript. Tested both report views at 320, 390, 768, 960 and 1,280 px and simulated forms at two widths | CI and human evaluation are separate |

**Next evidence needed.** A custodian must freeze a fresh, authorized multilingual comparison, the usual review process, disjoint groups, sample sizes and time budget. Independently adjudicate the complete batch and evaluate the teams' missed losses and effort before choosing an operating rule. The study does not establish customer demand, performance on future traffic or permission to deploy.

## Earlier decision · 31 December 2026 · Review priorities

**BLOCK both replacements. HOLD for live use.** The [new English search comparison](priority.md) gained 95 and lost 13 supported answers across 1,000 questions. The [Kiswahili reader replay](reader.md) gained 69 and lost six across 295. A short review changes which cases appear first. The decision still uses every case.

**Resume** with `git status --short --branch` and `git log -1 --oneline` in a checkout, then `python3 tools/verify.py`. Open `build/replay.html`. Run `python3 -m research.priority --review build/no-loss-prefix.json`. The expected exit is 2. The deliberately reordered file `build/reordered.json` must exit 3. To recreate sources and local highlights, follow [the CPU procedure](reader.md#rebuild-from-the-models).

The reader protocol was locked at local revision `16bc856`. The review protocol was locked at `edbc095` and blind file digests at `e99160b`. Local offline source manifest SHA-256 `9499bc98dec864cc853de290a8aed4c10b657b2daa10b377476978a3ed8fffaa`. Both passes ran 32 checks including 207 tests. The machine-readable G0 to G6 records are in `build/verification.json` after verification.

| Scope | Verified here | Remaining limit |
| --- | --- | --- |
| G0 and G1 · source and data | Rebuilt an isolated source copy and checked the English sample against earlier questions with independent word-set calculations | Unknown pretraining exposure and semantic duplicates |
| G2 and G3 · scores and inference | SQL checked 1,180 v6 and 2,590 v7 decisions. All six queues and all four budget cutoffs agreed. Both studies matched their second same-host run byte for byte on raw and compact outputs | Public pool sizes, fixed reader and one CPU host |
| G4 · decision | A queue with zero visible losses still returned 2. Reversing those IDs returned 3 | No fresh deployment study |
| G5 · reliability | Duplicate delivery, cancellation controls, 200 native comparisons and 2,384 training pairs passed | No live workload |
| G6 · delivery | 440 browser and Python service cases matched. Public and private views passed offline Chromium at five widths from 320 to 1,280 pixels. Keyboard controls, order changes, exports and simulated forms were checked | Hosted CI is separate from local checks |

**Next evidence needed.** Retire the new English cohort. Keep AfriQA diagnostic only. Use `python3 -m research.reader_review prepare` after raw inference to rebuild the two local review forms. Ten cases are ready. No human votes or deployment have been recorded. Obtain independent judgments, then lock fresh in-domain questions, a review budget, an audit of unreviewed cases, power and workload limits before any confirmation run.

## Earlier decision · AfriQA search study


**HOLD for live use. BLOCK a blanket machine translation replacement.** The [AfriQA experiment](afriqa.md) tested 295 Kiswahili questions over 289 English passages. The [protocol](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/871d6f11cc4ae1757e25845e985713da74f3a2de) was committed before model execution. The [implementation](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/51072898662a6985e27113964460ead5985a1f0b) passed [GitHub Actions](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions/runs/52961789299). It preserves the starter and all previous study results. No merges, human reviews or deployments took place in this study.

**Resume from the repository.** Check `git status --short --branch` and `git log -1 --oneline`, then run `python3 tools/verify.py`. Open `build/replay.html`. Run `python3 -m research.afriqa --gate 01` to reproduce the four losses and exit 2. The [data card](data.md) and [reproduction commands](afriqa.md#reproduce-the-result) cover the optional local-only view. Do not commit local passages, machine translations, author packets or model files.

| Question for the next review | Evidence or action |
| --- | --- |
| What improved? | E5 with machine translation only for the reader gained 35 exact supported answers and lost four. Translating both stages lost eight. The analyst can now verify a filtered export against its whole cohort. |
| What is still unresolved? | The strongest automatic path produced only 40/295 correct answers. The 30 references absent from their passages and 11 normalized Kiswahili questions overlapping earlier work limit interpretation. |
| Which data are retired? | All inspected AfriQA cases, the earlier TyDi results and the archive challenges. Reuse as diagnostics only. Keep any new evaluation separate. |
| What should happen next? | Inspect cases 9, 82, 137 and 275 with independent bilingual reviewers. Test intent and name preservation on separate development questions. Lock fresh confirmation data, power and service budgets before scoring. The transit study still needs real authoring and authorized workload tests. |

The local verifier completed 21 checks twice including 162 tests. Source manifest SHA-256 `909bdea5130ae17d4814e259ace1b1a1cd3d1fd8b2960e6e0ccd14f2831dab87`. Rebuild the seven gate records in `build/verification.json`. They cover the offline checks. Hosted CI, the CPU model runs and browser tests have separate scopes.

The first model run and an isolated same-host replay reproduced all 4,130 outcomes. Both raw and compact files matched byte for byte. SQL independently checked source and span outcomes. The public and local-only reports passed offline Chromium checks across five widths from 320 to 1,280 pixels. Each width covered 32 translation comparisons, 172 confidence settings, keyboard navigation and exports. An altered review returned 3. Browser/Python parity covered 440 service controls. The native reference comparison covered 200 inputs.

## Prior verification

The repository contains a working offline fixture, an external case comparison CLI, the model and data experiments, and the [measured results](results.md). Resume with `python3 tools/verify.py`. The verifier records hashes for the exact local controls. The latest hosted status is available in [GitHub Actions](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions/workflows/controls.yml).

| Area | Executed check | Independent challenge |
| --- | --- | --- |
| Scope | Ignored model cache and explicit source manifest | Isolated copy and artifact comparison |
| Data | 240 disjoint families with matched language variants | Injected split overlap and duplicate IDs |
| Scoring | Frozen controls, ranking metrics and answer spans | SQL reconstruction, wrong citations, missing trials and altered totals |
| Inference | Four replay cells, reordered bootstrap input and confidence thresholds | Dropped paired observations and joint-only failure case |
| Decision | All four decision outcomes and equality at the margin | Masked language loss, insufficient power, missing evidence and all-abstain behavior |
| Reliability | C++ parity for public rankings and 200 generated comparisons | Timeout, retry, conflicting updates, malformed arguments and cancellation |
| Delivery | TypeScript compilation and report regeneration | Clean source copy, phone-width layouts, keyboard navigation and case export |
| External answer quality | 939 human-annotated TyDi QA questions in four cells | Independent SQLite span checks, article recount and modified scores |
| Archived schedule | 4,000 requests replayed twice plus 12,000 warm lookups | SQL calendar and stop-order reconstruction, missing keys and duplicate records |
| Fresh collection | Reserved 240 unused trip IDs locally | Unit tests cover altered ballots, duplicate reviewer codes, disagreement and adjudication |
| Selective QA | 1,800 public questions in four development and challenge groups, then 150 separate pilot questions | Source suppression, SQLite span checks, scalar probability replay and per-family bootstrap |
| Interval reliability | Enumerated 12 hypothetical answer rates and sample-size combinations | Compared 60,000 simulated samples to the exact enumeration |

## Confidence study · 29 December 2026

**HOLD.** The [confidence study](confidence.md) preserved the [original protocol](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/759c99abdbeaf16fb9106032751abccd9963ed3e) and a [separate pilot protocol](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/5318189d5fa92d3c8c90e05401f4f1a48bb00390). The first policy changed no answers. The pilot avoided 65 unsupported E5 answers while leaving 85. It is too small to support release. Both cohorts are retired from confirmation. The public QA task does not represent rider requests.

The [verified implementation](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/49228a1aaeb3ac4695d54211d56008bb79d82f91) passed [hosted CI](https://github.com/eugeneabongo9-cmyk/kipimo-replay/actions/runs/52526288990), including the TypeScript rebuild, native parity, token ablation and exported cases. The full model reruns and Chromium checks ran locally.

Verified source manifest SHA-256 `58dd8fb39342611a931566318e8abbe8ca0f70d9027b1cdac0af03e57462bb04`. Run `python3 tools/verify.py` to reconstruct the two offline passes and the G0–G6 records in `build/verification.json`. Each pass completed 18 checks, including 143 tests. The strict comparison exited 2 on the masked regression. Both damaged controls exited 3. No review response or deployment was recorded.

A separate checkout with a different hash seed, the same CPU host and the same pinned assets matched all ten raw prediction files, the development lock and both compact summaries byte for byte. See the [original checksums](../evidence/selective-manifest.json) and [pilot checksums](../evidence/pilot-manifest.json). TypeScript and Python agreed on 440 service cases. All 200 C++ comparisons passed. Offline Chromium checked 172 settings at each of five widths from 320 to 1,280 pixels, including keyboard controls and case export.

## Service-day investigation

The [service-day study](service-day.md) uses the [v3 protocol frozen before scoring](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/1b76e1aa1622132feb92a020523cd5658bc0561f). The guarded lookup now handles 22 controlled question forms. It passed 5,696 historical challenges. The separate 75,924 time-boundary checks agreed with an independent SQL calculation. Production approval remains on hold for natural rider language and live traffic.

The clean-source replay passed 113 offline tests, 200 C++ comparisons, 440 browser parity controls, 5,696 Python and TypeScript archive comparisons, and all five fresh training stages. The earlier 638/640 synthetic study was reproduced on this host including the original hard-negative log, weights and prediction digest. The precise cause of the other host’s 636/640 score remains unknown. Browser checks covered 320, 390, 768, 960 and 1,280 pixel widths.

## Previous investigation

The [v2 protocol](../research/field_protocol.json) was published in [2724ee2](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/2724ee2350aa709fb415a05658570d17c5d84ab6) before scoring. The [field investigation](field-trials.md) blocks the frozen reranker and two-tool agent on critical metadata failures. The guarded lookup passed the archive challenge and stays offline. No GPU or live deployment was used.

The v2 local verification covered 91 offline tests, 7 numerical study checks, 200 randomized C++ comparisons, three viewport widths and the full field audit. A second source copy with an empty vector cache and a different hash seed reproduced both prediction files byte for byte using the same pinned model files on this host. Fresh training of the original synthetic model produced different weights and 636/640 correct answers. The earlier 638/640 result remains a historical observation.

## Earlier study commands

Start with `python3 tools/verify.py`. Run `python3 -m research.pilot` for the paired audit and `python3 -m research.interval_check --verify` for the coverage stress test. With the [pinned CPU environment and assets](confidence.md#independent-checks-and-reproduction), run `make confidence PYTHON=python` to regenerate the two confidence studies.

With the [service-day dependencies and archive](service-day.md#commands), run `make service` and `python3 -m research.training_replay --capture` to compare the schedule audit and fresh neural computation. With the [field dependencies and assets](field-trials.md#reproduction), run `make field && python3 -m tools.check_field` for the complete inference and corruption checks. Results and fresh authoring packets go in ignored local directories.

The next live-release decision requires a newly locked, representative in-domain comparison, independent human authors and reviewers, validated uncertainty and power, and an authorized end-to-end shadow workload. Start a new collection with `python3 -m research.review reserve` in a clean checkout. Existing author files are protected against overwrite. No human submission has been recorded.
