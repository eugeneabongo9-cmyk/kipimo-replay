# Data and model card

## Asset boundary

The repository contains original timetable examples, model and corpus revision locks, metrics and scripts. Public weights and datasets stay outside Git, in the ignored local cache. The fetch command verifies size and SHA-256. Inspect [the asset manifest](../research/assets.json) before fetching. Never supply account secrets. The full pinned selection takes approximately 342 MB of downloads, excluding Python packages. Allow additional local space for evidence, index memory and caches.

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
