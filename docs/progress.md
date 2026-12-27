# Verification status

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

## Current decision

The [v2 protocol](../research/field_protocol.json) was published in [2724ee2](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/2724ee2350aa709fb415a05658570d17c5d84ab6) before scoring. The [field investigation](field-trials.md) blocks the frozen reranker and two-tool agent on critical metadata failures. The guarded lookup passed the archive challenge and stays offline. No GPU or live deployment was used.

The last local verification covered 91 offline tests, 7 numerical study checks, 200 randomized C++ comparisons, three viewport widths and the full field audit. A second source copy with an empty vector cache and a different hash seed reproduced both prediction files byte for byte using the same pinned model files on this host. Fresh training of the original synthetic model produced different weights and 636/640 correct answers. The earlier 638/640 result remains a historical observation.

## Resume

Run `python3 tools/verify.py` for the offline checks. With the [field dependencies and assets](field-trials.md#reproduction), run `make field && python3 -m tools.check_field` for the complete inference and corruption checks. Results and fresh authoring packets go in ignored local directories.

The next live-release decision requires a newly locked, representative in-domain comparison, independent human authors and reviewers, validated uncertainty and power, and an authorized end-to-end shadow workload. Start a new collection with `python3 -m research.review reserve` in a clean checkout. Existing author files are protected against overwrite. No human submission has been recorded.
