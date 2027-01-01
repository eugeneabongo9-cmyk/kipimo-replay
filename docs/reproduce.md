# Reproduce the evidence

## Offline path

From the repository root on Python 3.10+ with SQLite, run `python3 tools/verify.py`. This executes two passes in separate directories on the same interpreter. Open `build/replay.html` locally. **Audit planner** opens on the Kiswahili example. Run `python3 -m research.review_audit` to reproduce the [review budgets and sampling bounds](review-audit.md). Choose **Review queue** for the English search comparison. Run `python3 -m research.priority` for both research cohorts and `python3 -m research.priority --review build/no-loss-prefix.json` to test the full-cohort veto. See the [review procedure](priority.md#reproduce-the-checks). For **Reader lab** use `python3 -m research.repair` or the [raw CPU setup](reader.md#rebuild-from-the-models).

**Translation study** retains the earlier reader-only comparison. Run `python3 -m research.afriqa` to check the compact study and `python3 -m research.afriqa_review FILE.json` for an exported review. See the [CPU procedure](afriqa.md#optional-cpu-run-with-highlighted-sources) for model execution and source highlighting. Select **Answer or abstain** for the earlier pilot results. Run `python3 -m research.pilot` for the independent offline checks. Follow the [optional CPU inference recipe](confidence.md#independent-checks-and-reproduction) to regenerate both studies. Try a trip runs locally in the browser. [Rebuild the service-day and training results](service-day.md). Trace replay uses newly executed control traces. Model studies and Field trials display verified snapshots. [Rebuild the external QA and transit studies](field-trials.md#reproduction).

**Try your own case.** Choose **Export case JSON** on the trace tab. The command below also works with the [included example](../examples/candidate.json).

```sh
python3 -m kipimo.compare examples/candidate.json
# Expected exit 2. Search lost a correct answer.
python3 -m kipimo.compare examples/repair.json
# Expected exit 0. No observed loss.
```

Pass multiple files for the same candidate version to aggregate descriptive counts by language. Provide four trials keyed 00, 10, 01, 11 for each question. Keep passage IDs in rank order identical across the two readers within a search configuration. Answers are exact text excerpts. A missing answer and citation pair denotes abstention. Set the optional event status to `timeout`, `invalid` or `error` when a call fails. Missing or duplicate trials invalidate the bundle and return 3. A valid collection with no measured loss remains descriptive. It has no authority to approve a production deployment.

## Model and dataset path

The tested machine used Linux x86-64, Python 3.12, a C++17 compiler, Make and CPU inference. Use the following commands in the root. Review [dataset and model terms](data.md) first.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-research.txt
export OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -m research.assets sw en e5 t5
python -m research.assets sw en e5 t5 --fetch
make study PYTHON=python
```

The first asset command prints sizes. The second downloads about 342 MB of revision-pinned public assets with SHA-256 validation. Allow several minutes for the full English reference ranking on a CPU. No account, remote inference or paid API is used. The direct Python dependencies are pinned. Transitive packages can vary. A cached vector key includes model and source digests, input order and encoding role. Use a clean checkout to measure cold execution.

### Run individual studies

| Command | Input and result |
| --- | --- |
| `make reader-study PYTHON=python` | Rebuild the translator comparisons and local reader report after the v6 fetch |
| `make priority-study PYTHON=python` | Recreate the frozen queues, score both studies and show both sources after the reader study |
| `python -m research.token_ablation` | Rebuild matched route-token outcomes without weights |
| `python -m research.ranking` | E5 and synthetic schedules → training pairs, weights and four ranker evaluations |
| `python -m research.study` | Saved ranker → family bootstrap, calibration and agent traces |
| `python -m research.models` | FLAN-T5 → two prompts crossed with two retrieval configurations |
| `python -m tools.check_models` | Seven numeric, leakage and corruption checks on the local study |
| `make native` then `python -m tools.native_check` | Compile the shared object and compare 200 generated test rankings |
| `python -m research.miracl sw` then `python -m research.native sw` | Public retrieval, then exact C++ comparison. Substitute `en` for the first English shard |
| `python -m research.audit` | Recompute public scores in SQLite and reconcile the synthetic results |

Generated files go in `build/`. Compare scores and ranking hashes with [the saved manifest](../evidence/manifest.json). Timings vary. A clean full research run is an opt-in check. Hosted CI runs the fast controls, compiles the native backend, rebuilds the TypeScript and compares the report and tokenizer results to their published snapshots.

## Updating the evidence

After independent audit, `python -m tools.snapshot` refreshes the published summaries. Review all changed numbers. When changing the interface, run `npm ci --ignore-scripts` and `npm run build`. Regenerate `python3 -m kipimo demo` and copy `build/replay.html` to `docs/replay.html`. Run the offline verifier, review the diff and ensure no cache files appear.

## Safety and limits

The downloader uses a fixed manifest and refuses oversized or mismatched assets. Keep local model caches trusted. The explorer renders text through DOM text nodes, uses a local content security policy and exports the selected trace or a filtered AfriQA review with cohort totals. Never publish the local study HTML containing raw text. Keep private inputs out of example commits. The native backend accepts buffers created by the Python index in the same process. The bounded batch runner cancels work not yet started and lets active calls finish. The revision agent enforces action and word budgets and allows one retry of the initial search. Its timeout tests simulate failure. A network deployment would need real request deadlines and authenticated service boundaries.
