# Where does translation help?

**Decision · Keep the current system in place.** Translating a Kiswahili question before the reader helped the most with E5. That change gained 35 supported answers and lost four. It also left 255 of 295 attempts without an exact, supported answer. The predeclared rule blocks this replacement. Live approval stays on hold.

[Open the offline report](https://github.com/eugeneabongo9-cmyk/kipimo-replay/raw/51072898662a6985e27113964460ead5985a1f0b/docs/replay.html) · [Locked study design](https://github.com/eugeneabongo9-cmyk/kipimo-replay/commit/871d6f11cc4ae1757e25845e985713da74f3a2de) · [Case outcomes](../evidence/afriqa.json) · [Checksums](../evidence/afriqa-manifest.json)

![Correct answers on 295 questions. Original 9, translate for search 3, translate for reader 40, translate for both 27.](translation.svg)

## Follow one failure

In **Translation study**, keep **E5** and **Machine** selected. Click **Both stages** and choose **Case 69** under **Lost**. The Kiswahili question concerns languages spoken in Tanzania. The automatic translation asks about wars. The translated search misses the designated passage. Restoring the original question for search recovers the exact answer even though the reader still sees the flawed translation. This is also a warning about the metric. A matching span cannot prove that a model understood the question.

Now choose **Case 9**. Translating the football question loses the team and coach. Search with the original wording still finds the passage, but the translated reader question produces the wrong span. Only the original configuration succeeds. Inspect cases 82, 137 and 275 for the other three losses under reader-only translation.

## What changed

[Ogundepo et al. (2023)](https://aclanthology.org/2023.findings-emnlp.997/) supply original African-language questions, translations and evidence in another language. Earlier Kipimo studies used different English and Kiswahili questions. AfriQA lets us hold the underlying question and English corpus fixed while changing the wording at just one stage. The experiment scores **English extraction**. It does not score a Kiswahili reply.

We used the [Swahili gold-passage test file](https://github.com/masakhane-io/afriqa/blob/5c29933753692c28773c34ac1f68482007f1d2bb/data/gold_passages/swa/gold_span_passages.afriqa.swa.en.test.json). It contains 295 rows and 289 distinct passages. The separate query file has a different denominator. Every passage entered the shared search index. We never generated a per-question shortlist from labels. This restricted pool is easier than searching the open web.

We ran the [OPUS-MT multilingual English model](https://huggingface.co/Helsinki-NLP/opus-mt-mul-en) locally, once per question. Each experiment passes either the original or the same translated question to each stage. Human wording is a separate comparison. Both English variants share a single original baseline, giving seven distinct configurations per retriever. The models receive neither a title nor an answer key. A correct result requires the designated passage and the exact reference text after trimming edge whitespace.

### Machine translation

| Search | English wording used for | Right source / 295 | Supported / 295 | Gained | Lost |
| --- | --- | ---: | ---: | ---: | ---: |
| E5 | Neither · 00 | 196 | 9 | — | — |
| E5 | Search · 10 | 120 | 3 | 2 | 8 |
| E5 | Reader · 01 | 196 | **40** | 35 | 4 |
| E5 | Both · 11 | 120 | 27 | 26 | 8 |
| BM25 | Neither · 00 | 97 | 6 | — | — |
| BM25 | Search · 10 | 99 | 2 | 0 | 4 |
| BM25 | Reader · 01 | 97 | 20 | 17 | 3 |
| BM25 | Both · 11 | 99 | **24** | 23 | 5 |

Gains and losses compare each row with its own original baseline. E5 lost 76 source hits when search used machine translation. With translated reader wording fixed, the original search recovered 15 supported answers and gave up two relative to translated search. That explains the 13-answer difference. BM25 went the other way, with four more supported answers when both stages used English.

The four-cell E5 changes add up. The isolated search change cost six answers. The isolated reader change gained 31. Their interaction cost another seven, leaving a net gain of 18 when both stages changed. The BM25 effects were −4, +14 and +8, also totaling +18. Equal totals mask different failure mechanisms.

### What if a human supplies the English question?

| Search | Original | Search only | Reader only | Both |
| --- | ---: | ---: | ---: | ---: |
| E5 | 9 | 11 | 105 | 129 |
| BM25 | 6 | 8 | 57 | 112 |

The human search wording retrieved the source 255 times with E5 and 209 with BM25. With the E5 source held fixed at the original retrieval, the human reader wording gave 105 correct answers against 40 with the automatic wording. This makes translation quality worth investigating. The human questions are supplied in advance and provide no evidence of automatic performance on new traffic.

## How certain is the comparison?

We connected questions sharing a normalized title, passage or supplied question in either language. Missing titles never create a connection. The 277 connected groups receive equal weight. We resampled whole groups with replacement 10,000 times, preserving all stages. Seed 51231 and a Bonferroni adjustment across three paired contrasts were fixed before scoring. The table reports differences in percentage points. The earlier tables count questions directly.

| E5 machine comparison | Mean difference | Adjusted interval |
| --- | ---: | ---: |
| Reader only minus original | +11.19 | +6.32 to +16.43 |
| Both stages minus original | +6.50 | +1.62 to +11.55 |
| Reader only minus both | +4.69 | +1.44 to +8.30 |

The last comparison supports the research hypothesis on this pool. The intervals are descriptive. All systems search the same passages, and the sample does not represent live rider requests. The interval calculation does not establish statistical power for a deployment.

**Label quality.** Of the 295 references, 256 matched at the supplied offsets, nine occurred elsewhere after trimming and 30 were absent from the passage. The primary denominator retains all attempts. The extractable subset gives 40/265 for reader-only translation and 27/265 for both. The report flags absent references separately. A failed exact match can also reflect a valid alternative answer that was never labeled.

**Overlap.** The [post-study check](../research/afriqa_overlap.py) reconstructed all 2,889 previously used TyDi rows. Eleven normalized Kiswahili questions and 57 titles recurred. No English question or passage matched exactly after normalization. The [counts](../evidence/afriqa-overlap.json) can overlap. We kept all locked observations, performed no fitting and retired the cohort. Semantic duplicates and exposure during model pretraining remain possible.

## Reproduce the result

From the repository root at [the evaluated revision](https://github.com/eugeneabongo9-cmyk/kipimo-replay/tree/51072898662a6985e27113964460ead5985a1f0b), run the following without keys or downloads.

```sh
python3 -m kipimo demo
python3 -m research.afriqa
python3 tools/verify.py
```

Open `build/replay.html` locally. Select **Gained** and **Export review JSON**. The two commands below intentionally exit 2. Even the gains-only view reports all four lost cases in the selected cohort.

```sh
python3 -m research.afriqa --gate 01
python3 -m research.afriqa_review afriqa-e5-mt-01-all-gain.json
```

Pass the actual location of the download. The [verifier](../research/afriqa_review.py) reconstructs the chosen cases, labels, counts, digest and decision from the trusted checkout. It rejects changed, duplicate or missing information with exit 3. A control or human reference returns 4 for HOLD. An unmodified study audit returns 0. No exported review can approve a release or authenticate its author.

### Optional CPU run with highlighted sources

Review the [data and model terms](data.md) first. The new profile requires approximately 546 MB of pinned assets plus dependencies and working space. Tested on Linux x86-64 with Python 3.12. Use a fresh checkout for a changed environment. The runner preserves differing previous outputs.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-afriqa.txt
export OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1
python -m research.afriqa_run fetch
make afriqa PYTHON=python
```

Open `build/afriqa/private.html` locally. It contains the source passages, questions, translations and exact highlights. Keep that file and `events.json` outside Git. To reproduce the overlap check as well, install `requirements-field.txt` in the same environment, run `python -m research.assets tydi --fetch`, then `python -m research.selective_run fetch` and `python -m research.afriqa_overlap`.

The [runner](../research/afriqa_run.py) uses the original SentencePiece source and target models with the [quantized ONNX conversion](https://huggingface.co/Xenova/opus-mt-mul-en). Greedy decoding stops at EOS or 48 tokens. No output hit the cap or was empty. The reader uses the same 384-token input and 32-subword span limits as the earlier XLM-R study. [SQL](../research/afriqa.sql) independently slices Unicode spans in the raw log. Every one of 4,130 outcomes agreed. The offline verifier recounts the compact outcomes separately.

| Local CPU observation | Initial run | Clean replay |
| --- | ---: | ---: |
| Elapsed prediction time including model setup | 151.321 s | 156.920 s |
| Translation p50 / p95 | 192.3 / 351.7 ms | 198.3 / 358.0 ms |
| Reader evaluations after within-case reuse | 2,414 | 2,414 |
| Peak process memory on Linux | 1,918,676 KiB | 1,919,544 KiB |

Both runs used the same host, two reader workers and two ONNX threads per session. The second used a separate source directory, copied checked assets, new processes and a different Python hash seed. Raw event files and compact evidence matched byte for byte. The compact file records the raw SHA-256. These timings cover offline work with repeated inputs and shared computations. Service response times remain unmeasured.

## What would change the decision?

1. Have independent bilingual reviewers examine the four losses and the absent references. Preserve these cases as development examples.
2. On disjoint development questions, test whether a translator that better preserves entities and intent helps the reader. Keep original-language retrieval as the E5 control and compare against BM25 separately.
3. Before a new confirmation run, lock a fresh sample, error budgets, paired power and a latency limit. An improvement must survive a separate review of losses. Transit deployment also requires a representative rider study and authorized workload measurements.
