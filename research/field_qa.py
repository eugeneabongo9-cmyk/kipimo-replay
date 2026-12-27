"""Two frozen searches crossed with two CPU readers on external gold passages."""

import hashlib
import json
from time import perf_counter

from .assets import OUT, ROOT, assets, sha, write_json
from .retrieval import BM25

POLICY = json.loads((ROOT / "research/field_protocol.json").read_text())
LANG = {"en": "english-", "sw": "swahili-"}
CELLS = ("00", "01", "10", "11")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def data():
    import pyarrow.parquet as pq

    rows = pq.read_table(assets("tydi")["dev.parquet"]).to_pylist()
    for lang, prefix in LANG.items():
        items = sorted(
            (r for r in rows if r["id"].startswith(prefix)), key=lambda r: r["id"]
        )
        if len(items) != POLICY["qa"]["sizes"][lang] or len(
            {r["id"] for r in items}
        ) != len(items):
            raise ValueError("Unexpected or duplicate QA cases")
        for r in items:
            refs = r["answers"]["text"]
            if (
                not r["title"]
                or not refs
                or not any(x.strip() and x in r["context"] for x in refs)
            ):
                raise ValueError("Unusable human reference")
        yield lang, items


def quoted(text, raw):
    value = raw.strip()
    i = text.find(value)
    return [i, i + len(value)] if value and i >= 0 else None


def best_span(encoding, start, end):
    """Enforce a contiguous window in sequence 1. Earlier start and end break ties."""
    import numpy as np

    indices = [
        i
        for i, (seq, off) in enumerate(zip(encoding.sequence_ids, encoding.offsets))
        if seq == 1 and off[1] > off[0]
    ]
    if not indices:
        return None
    if not np.isfinite(start).all() or not np.isfinite(end).all():
        raise ValueError("Invalid span logits")
    left = np.array(indices)
    right = left[:, None] + np.arange(32)
    legal = (right <= left[-1]) & np.isin(right, left)
    scores = start[left, None] + end[np.minimum(right, len(end) - 1)]
    row, width = np.unravel_index(
        np.argmax(np.where(legal, scores, -np.inf)), scores.shape
    )
    return [encoding.offsets[left[row]][0], encoding.offsets[right[row, width]][1]]


class Extractor:
    def __init__(self):
        from tokenizers import Tokenizer

        from .models import session

        p = assets("xlm")
        self.tok = Tokenizer.from_file(str(p["tokenizer.json"]))
        self.tok.enable_truncation(max_length=384, strategy="only_second")
        self.net = session(p["xlm.onnx"])

    def __call__(self, question, passage):
        import numpy as np

        encoding = self.tok.encode(question, passage)
        ids = np.array([encoding.ids], dtype=np.int64)
        start, end = self.net.run(
            ["start_logits", "end_logits"],
            {"input_ids": ids, "attention_mask": np.ones_like(ids)},
        )
        return best_span(encoding, start[0], end[0])


def retrieve(encoder, questions, corpus):
    """Keys are hashes of passage content. This API accepts no labels, IDs or titles."""
    import numpy as np

    keys = sorted(corpus)
    index = BM25((k, corpus[k]) for k in keys)
    vectors = encoder.encode([corpus[k] for k in keys], "passage")
    scores = encoder.encode(questions, "query") @ vectors.T
    if not np.isfinite(scores).all():
        raise ValueError("Invalid retrieval scores")
    return [
        (next(iter(dict(index.search(q, 1))), None), keys[int(scores[i].argmax())])
        for i, q in enumerate(questions)
    ]


def predict(questions, corpus, encoder, generator, extractor):
    from .models import PROMPTS

    for question, pair in zip(
        questions, retrieve(encoder, questions, corpus), strict=True
    ):
        # Reuse the same prediction when both search methods return the same passage.
        answers = {}
        for key in dict.fromkeys(pair):
            if key is None:
                answers[key] = (None, None)
                continue
            text = corpus[key]
            raw = generator.generate(
                PROMPTS["minimal"].format(question=question, passage=text)
            )
            answers[key] = (quoted(text, raw), extractor(question, text))
        yield [{"source": key, "span": span} for key in pair for span in answers[key]]


def score(row, trial, corpus):
    if trial["span"] is None:
        return 0
    start, end = trial["span"]
    text = corpus[trial["source"]]
    if not (0 <= start < end <= len(text)):
        raise ValueError("Out-of-range quote")
    return int(
        text == row["context"]
        and text[start:end].strip() in {v.strip() for v in row["answers"]["text"]}
    )


def run():
    from .models import Encoder, Reader

    clock = perf_counter()
    encoder, generator, extractor = Encoder(), Reader(), Extractor()
    rows = []
    for lang, items in data():
        corpus = {digest(r["context"]): r["context"] for r in items}
        stream = predict(
            [r["question"] for r in items], corpus, encoder, generator, extractor
        )
        for i, (item, cells) in enumerate(zip(items, stream, strict=True)):
            rows.append(
                dict(
                    id=item["id"],
                    language=lang,
                    cells=dict(zip(CELLS, cells)),
                    success=[score(item, c, corpus) for c in cells],
                )
            )
            if i % 100 == 0:
                print(
                    lang, i + 1, round(perf_counter() - clock, 1), "seconds", flush=True
                )
    write_json(OUT / "field-qa-events.json", rows)
    print(len(rows), "questions", sha(OUT / "field-qa-events.json"))


if __name__ == "__main__":
    run()
