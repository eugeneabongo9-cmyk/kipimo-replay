# Did the new translator fix the reader?

**NLLB recovered three earlier lost answers and introduced six new losses against OPUS.** Adding the original Kiswahili question to NLLB recovered all four earlier losses, yet it lost ten answers OPUS had right. Both replacements are blocked under the full-cohort rule. The comparison with an untranslated reader alone would hide that distinction.

[Reader protocol](../research/repair_protocol.json) · [Anonymized outcomes](../evidence/reader-repair.json) · [Evidence checksums](../evidence/reader-repair-manifest.json) · [Review priorities](priority.md)

## Translation quality on separate questions

The [AfriQA](https://aclanthology.org/2023.findings-emnlp.997/) development file supplied 417 human-translated Kiswahili questions. We excluded 26 pairs with high word-set overlap against earlier studies or previous selections. This left 391 for wording checks. The screen cannot detect every paraphrase. The translation models saw only the Kiswahili text.

| Measure | OPUS | NLLB | What it checks |
| --- | ---: | ---: | --- |
| Corpus chrF2++ | 25.43 | 67.25 | Character and word sequence overlap with one human translation |
| All eligible words and digits retained | 133/241 | 224/241 | Shared digits and noninitial capitalized words of three or more letters |
| English question word matched | 139/368 | 285/368 | First recognized question word in the human and machine versions |

The [chrF++ paper](https://aclanthology.org/W17-4770/) explains the use of word and character sequences. We used case-sensitive SacreBLEU 2.5.1, character orders through six, word orders through two and beta two. An independent recount of the clipped matches reproduced both corpus scores to six decimal places. OPUS reached the 48-token cap once in development. Neither method produced empty text. No replay translation hit the cap.

The anchor check gained 97 and lost six eligible rows. The question-word check gained 159 and lost 13. A name or question word can survive while the meaning changes. These are surface checks. Bilingual review is pending.

## Exact answers on the retired replay

The [previous study](afriqa.md) held 295 Kiswahili questions and 289 English passages. E5 searched in Kiswahili and returned the designated passage 196 times. We fixed that retrieval and varied the translator and whether the original question followed the translation. Every variant used the same XLM-R model with a 384-token input limit and a maximum 32-subword answer. A correct answer requires the designated source and the trimmed English reference. We retained all 30 cases with absent references.

| Reader input | Supported / 295 | Gained vs OPUS | Lost vs OPUS | Earlier losses recovered / 4 | Mean change in percentage points by family, adjusted interval |
| --- | ---: | ---: | ---: | ---: | --- |
| OPUS | 40 | 0 | 0 | 0 | Reference |
| NLLB | 103 | 69 | 6 | 3 | +21.18 [14.86, 27.56] |
| OPUS plus original | 36 | 7 | 11 | 0 | −1.50 [−5.05, 1.93] |
| NLLB plus original | 102 | 72 | 10 | 4 | +21.24 [14.38, 28.16] |

The raw change with both interventions was +62, comprising +63 from the translator, −4 from adding the original and +3 from their interaction. The interval calculation gives equal weight to the 277 connected question families. We resampled complete families together 10,000 times, with seed 61031 and a Bonferroni adjustment across the three comparisons. A larger question count can coexist with a smaller family average. The intervals describe this inspected pool and do not establish readiness on new data.

In **Reader lab**, open **Four earlier losses**, choose **Case 275** and select **NLLB + Kiswahili**. Only that translated variant recovers this case. It retains all nine original-language successes, which earns HOLD against the untranslated reader. Its ten losses against OPUS still block replacing OPUS. Change the comparison dropdown to see both results.

The six losses from OPUS to NLLB were cases 16, 51, 154, 173, 216 and 289. Three predictions included extra text, one was a partial answer and two had different text. These mechanical categories help triage. They cannot establish whether a reader would accept an alternative answer. [Research on answer equivalence](https://aclanthology.org/2022.emnlp-main.20/) explains why string matching alone can misrepresent answer quality.

## Rebuild from the models

The standard-library path needs only `python3 -m research.repair`. The two commands below demonstrate the choice of comparator. Expected exit codes are 2 and 4, respectively.

```sh
python3 -m research.repair --gate 10
python3 -m research.repair --base sw --gate 11
```

For a **Reader lab** export, use `python3 -m research.repair --review` followed by the file location. This verifier checks the full cohort even for a filter showing only gains. **Review queue** exports instead use `python3 -m research.priority --review`.

For raw inference, read [the data and model terms](data.md) before fetching approximately 1.49 GB of assets. Allow extra space for dependencies and working files. This profile ran on a Linux x86-64 CPU with Python 3.12. NLLB carries research and noncommercial restrictions. Keep all weights, questions, translations and ballot files local.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-repair.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -m research.repair_run fetch
make reader-study PYTHON=python
make priority-study PYTHON=python
```

The [reader runner](../research/repair_run.py) uses the pinned quantized translators. NLLB uses the Swahili Latin source token and English Latin target token, fixed batches of eight with padding, and cached greedy decoding. Both models stop at EOS or 48 content tokens. OPUS uses the previous study’s greedy implementation. No fitting or parameter search took place. Open `build/repair-study/reader-local.html` for private reader highlights or `build/priority/local.html` for both arms of a queue entry.

The original reader protocol was committed at `16bc856` before inference. Two saved same-host runs used separate directories. Raw prediction SHA-256 was `73e1fcd6b245f974abbea9181e4cf96670d24802a6b571f1395d17be0acf65be` in both. We reran the [raw audit](../research/repair_audit.py) on each output. Independent SQL agreed on all 1,180 outcomes and compact evidence matched byte for byte. Prediction time including setup was 357.561 s and 359.959 s. Peak memory was 4,297,052 and 4,259,144 KiB. These are offline pipeline observations. Neither run measured live service latency.

## Independent review

After inference, run `python3 -m research.reader_review prepare`. This creates A and B forms with independent aliases for the four earlier losses and six OPUS-to-NLLB losses. Keep the private mapping key separate. Each reviewer sees the two variants in the opposite order from the other reviewer. Rate preservation of the question’s meaning and support for each proposed answer. The packet is deliberately enriched for regressions. Its agreement rate cannot estimate overall accuracy.

Run `python3 -m research.reader_review compare A.json B.json` with completed ballots in slot order. The tool flags disagreements and unclear ratings. A separate adjudicator must resolve them before using any qualitative conclusion. The forms and parser were tested with simulated votes only. No human reviews have been collected, no ballot authenticates independence and no vote changes the frozen exact scores.
