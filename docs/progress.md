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

## Release boundary

The software is usable for controlled comparisons. The **model release is on hold**. The deterministic fixtures are public controls. The synthetic evaluation has been inspected and should not be reused as fresh confirmation for a new candidate. A separately adjudicated bilingual set, validation of interval coverage, production load measurements and an adequate number of independent cases remain open. The English public study covers one predetermined shard. No GPU, live-service or production deployment was performed.

The next question is whether noisy or missing route metadata changes the preference for a direct lookup. Establish that comparison on new, reviewed cases before adapting the reranker.
