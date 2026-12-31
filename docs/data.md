# Data and model card

## Asset boundary

The repository contains original timetable examples, model and corpus revision locks, metrics and scripts. Public weights and datasets stay outside Git, in the ignored local cache. The fetch command verifies size and SHA-256. Inspect [the asset manifest](../research/assets.json) before fetching. Never supply account secrets. The original pinned selection takes approximately 342 MB of downloads, excluding Python packages. Allow additional local space for evidence, index memory and caches.

| Source | Use | Scope and terms |
| --- | --- | --- |
| [MIRACL topics and judgments](https://huggingface.co/datasets/miracl/miracl) | Development-set retrieval only | Follow [the upstream attribution and license notes](https://github.com/project-miracl/miracl). No generated-answer labels |
| [MIRACL corpus](https://huggingface.co/datasets/miracl/miracl-corpus) | Wikipedia passage retrieval | Preserve original attribution and applicable source terms. Swahili uses every shard. English uses the first shard only |
| [Multilingual E5 small](https://huggingface.co/Xenova/multilingual-e5-small) | 384-dimensional normalized embeddings | Quantized ONNX conversion of [intfloat multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small). Prefix each input as a query or passage |
| [FLAN-T5 small](https://huggingface.co/Xenova/flan-t5-small) | Short generation experiment | Quantized ONNX conversion of [Google FLAN-T5 small](https://huggingface.co/google/flan-t5-small). Greedy decoding, 12 generated tokens maximum |

Refer to each upstream model card for current permitted uses and limitations. The loader reads tokenizer JSON and ONNX graphs from pinned revisions. It does not execute remote repository Python.

## Evaluation boundaries

The controls use invented timetables. The larger controlled study groups translations and route variants by synthetic line name. Training, tuning, calibration and evaluation have 100, 30, 30 and 80 distinct families. Each family has routes 1, 2, A and B in both languages. Each query has structured line and route fields. These are assumed available at inference time. Current and historical passages have explicit revision numbers. Pending and ambiguous notices require abstention. The underlying text patterns repeat across splits. Different names alone do not demonstrate generalization to new domains or naturally written questions.

The public retrieval comparison is separate. All dev queries enter the denominator. Binary relevance treats unjudged documents as non-hits during evaluation only. A query-aware inverted index keeps postings for terms appearing in the batch without using relevance judgments to choose documents. Query sets across languages are independent. The English shard has very limited coverage. Scores are exploratory and have no leaderboard standing.

No fluent reviewer has adjudicated the bilingual examples. There is no passenger data, external traffic or production monitoring. Production use requires independent labeling, a fresh holdout, term review and an explicit latency and reliability budget.


## External QA and schedule extension

The [second manifest](../research/field_assets.json) adds approximately 318 MB. The [study record](field-trials.md) documents corpus construction, observed label issues and the operational limits of the schedule experiment.

| Source | Local use |
| --- | --- |
| [TyDi QA](https://github.com/google-research-datasets/tydiqa) and [validation data](https://huggingface.co/datasets/google-research-datasets/tydiqa) | Gold Passage English and Swahili validation questions, contexts and human reference answers. Follow the upstream terms and underlying Wikipedia attribution requirements. The repository publishes aggregate metrics and compact outcomes without passages or questions |
| [deepset distilled XLM-R](https://huggingface.co/deepset/xlm-roberta-base-squad2-distilled) and [ONNX conversion](https://huggingface.co/onnx-community/xlm-roberta-base-squad2-distilled-ONNX) | Quantized CPU model trained for extractive QA. The English SQuAD2 fine-tuning task differs from this evaluation. The reader always selects a passage span when available |
| [MBTA archive](https://github.com/mbta/gtfs-documentation/blob/master/reference/gtfs-archive.md) and [developer terms](https://github.com/mbta/gtfs-documentation) | Historical Fall 2025 schedule. No real-time positions, passenger records or live directions. Keep the feed and all generated review packets outside public Git |

Review the terms of the source artifacts before fetching or sharing. The blind review workflow operates locally. Its packets contain scheduled service data and future contributors’ questions. Store reviewer identities separately and use only pseudonymous codes. A CSV code cannot establish a person’s identity, independence or fluency.

## April 2026 service-day extension

[The service protocol](../research/service_protocol.json) pins a separate MBTA historical snapshot of 24,681,342 bytes. See [service-day results and terms](service-day.md) before fetching it. The browser uses eight fictional records. The two training feature snapshots contain synthetic query and document identifiers with their numeric feature differences. They contain no passenger data or neural weights. A separate small model file preserves the original learned coefficients.

## Source removal and confidence studies

The [v4 protocol](../research/selective_protocol.json) pins the additional 26,918,058-byte [TyDi QA Gold Passage training file](https://huggingface.co/datasets/google-research-datasets/tydiqa/tree/da78f23f9119363459acbaf46bf89426ff26c259/secondary_task). Follow the same attribution and redistribution terms as the validation data. The study reuses the E5 and XLM-R models above. Only compact outcomes, anonymous numeric predictions, model coefficients and checksums are included.

The 1,800 primary questions and the [150 follow-up questions](../research/pilot_protocol.json) come from public training data. We excluded normalized title, question and context repeats against the English and Kiswahili validation rows and earlier selections. Question word-set similarity of at least 0.8 also excludes a row. Semantic paraphrases and cross-language equivalents can escape these filters. Pretraining exposure is unknown.

The [model and results](confidence.md) document the logistic support predictor, its separate scaling step, eligibility rules and failures. Its output estimates exact span and source agreement in the sampled pools. It cannot certify truth or safety on other traffic. Keep all raw contexts, embeddings and review packets out of Git.

## AfriQA translation study

[Ogundepo et al., AfriQA (EMNLP Findings, 2023)](https://aclanthology.org/2023.findings-emnlp.997/) collected the cross-language questions and references. This study uses the [Masakhane GitHub snapshot](https://github.com/masakhane-io/afriqa/tree/5c29933753692c28773c34ac1f68482007f1d2bb) of Swahili gold passages. The upstream README and [dataset card](https://huggingface.co/datasets/masakhane/afriqa-gold-passages) display different Creative Commons notices. Check applicable terms and underlying Wikipedia attribution before redistribution. Raw passages, questions, generated translations and the local HTML stay in ignored folders.

The [additional manifest](../research/afriqa_assets.json) pins [OPUS-MT mul-en](https://huggingface.co/Helsinki-NLP/opus-mt-mul-en) source and target SentencePiece models and vocabulary. Quantized encoder and decoder weights come from [Xenova](https://huggingface.co/Xenova/opus-mt-mul-en). The study reuses the locked E5 and XLM-R files. No service receives the questions. The automatic translator can change names, dates and intent. Human wording is only a diagnostic control.

The [study](afriqa.md) explains the scoring, label defects, previous question overlap and resource measurements. The public evidence keeps an integer case ID, a family ID, reference status, translation status flags and one seven-character string per search method. The positions encode original, machine search, machine reader, machine both, human search, human reader and human both. Y denotes exact supported success, S a span miss on the right passage, D the wrong passage, N no retrieval and ? a retrieved designated passage with no extractable reference. Filter on the separate reference label to count all absent references, including those where search missed the passage.

## Reader comparison and review queues

The [reader asset list](../research/repair_assets.json) adds the AfriQA development pairs and the [quantized NLLB conversion](https://huggingface.co/Xenova/nllb-200-distilled-600M) at revision `261c31d1a5732c67cdd16d80e8d6088507c7ccea`. The [original Meta model card](https://huggingface.co/facebook/nllb-200-distilled-600M) lists CC BY-NC 4.0 and describes a research model outside the scope of production deployment. This is an offline, noncommercial comparison. No weights, raw sources, text predictions, votes or assignment keys ship with the report.

The [v6 reader comparison](reader.md) uses separate development wording checks and the retired AfriQA answer replay. In the compact file, cell order is OPUS, NLLB, OPUS with the original and NLLB with the original. For span misses, F denotes a normalized text match, L extra text around the reference, P a partial reference and X other text. They all remain misses.

The [v7 priority study](priority.md) uses a new English sample from the pinned TyDi QA training file and two archived reader arms. Its case numbers start at zero within each study. The AfriQA report maps each queue position back to the original nonconsecutive case identifier. The compact artifact contains the ID, change category, two margin scores in integer millionths, and two outcome codes. Y denotes an exact answer with the correct source, S a span miss, D a passage miss and ? an absent reference in a correctly retrieved passage. The report separately identifies unchanged cases and excludes them only from the work queue.

Raw predictions and ID mappings remain under ignored build paths. Exported queue IDs can still be linked to the public benchmark. A queue checksum detects drift against a trusted checkout. It cannot authenticate an author or safeguard an altered copy of the entire repository. The independently verified full-cohort decision controls the release demonstration. Any new operational use requires its own data rights, review and service evaluation.
