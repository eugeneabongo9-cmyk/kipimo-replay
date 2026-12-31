"""Pinned CPU experiment. This module never downloads assets during evaluation."""

import argparse
import json
import math
import os
import platform
import sqlite3
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from .assets import CACHE, OUT, ROOT, assets, check, sha, write_json
from .field_qa import digest, retrieve
from .selective_run import norm

CONFIG = ROOT / "research/afriqa_protocol.json"
EXTRA = ROOT / "research/afriqa_assets.json"
DATA = "gold_span_passages.afriqa.swa.en.test.json"
WORK = OUT / "afriqa"
LOCKS = {
    CONFIG: "ecc33be1ac0c0e70025d416d5879d86d50fe8e639411eb78ac6a4691391885fa",
    EXTRA: "99dc761d36726023ddc1e8abf83ff5cd17aeca0150b3e923356fecba8e094bf6",
}
# (search wording, reader wording). 0 = original, 1 = OPUS, 2 = human.
CROSSES = ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (0, 2), (2, 2))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inputs(fetch=False):
    for p, expected in LOCKS.items():
        require(sha(p) == expected, "Predeclared AfriQA study changed")
    for name, meta in json.loads(EXTRA.read_text()).items():
        path = CACHE / name
        if fetch and not path.exists():
            path.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                tmp = Path(stream.name)
                try:
                    with urllib.request.urlopen(meta["url"], timeout=120) as response:
                        while chunk := response.read(1048576):
                            stream.write(chunk)
                            require(
                                stream.tell() <= meta["bytes"],
                                "Unexpected download size",
                            )
                    stream.close()
                    check(tmp, meta)
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
        check(path, meta)
    for profile in ("xlm", "e5"):
        assets(profile, download=fetch)
    rows = [
        json.loads(line)
        for line in (CACHE / DATA).read_text(encoding="utf8").splitlines()
    ]
    require(
        len({int(r["id"]) for r in rows}) == len(rows) == 295,
        "Incomplete AfriQA partition",
    )
    require(len({r["context"] for r in rows}) == 289, "Wrong document pool")
    return rows


class Translator:
    """Use the original source and target tokenizers with the shared Marian vocabulary."""

    def __init__(self):
        import sentencepiece

        from .models import session

        folder = CACHE / "opus"
        self.source = sentencepiece.SentencePieceProcessor(
            model_file=str(folder / "source.spm")
        )
        self.target = sentencepiece.SentencePieceProcessor(
            model_file=str(folder / "target.spm")
        )
        self.vocab = json.loads((folder / "vocab.json").read_text(encoding="utf8"))
        self.lookup = {v: k for k, v in self.vocab.items()}
        require(
            [self.vocab[t] for t in ("</s>", "<unk>", "<pad>")] == [0, 1, 64171],
            "Bad vocabulary",
        )
        self.encoder = session(folder / "encoder_model_quantized.onnx")
        self.decoder = session(folder / "decoder_model_quantized.onnx")

    def __call__(self, text):
        import numpy as np

        pieces = self.source.encode(text, out_type=str)
        require(0 < len(pieces) < 512, "Source outside translation budget")
        ids = np.array([[self.vocab.get(p, 1) for p in pieces] + [0]], dtype=np.int64)
        mask = np.ones_like(ids)
        states = self.encoder.run(
            ["last_hidden_state"], {"input_ids": ids, "attention_mask": mask}
        )[0]
        result = [64171]
        for _ in range(48):
            logits = self.decoder.run(
                ["logits"],
                {
                    "encoder_attention_mask": mask,
                    "input_ids": np.array([result], dtype=np.int64),
                    "encoder_hidden_states": states,
                },
            )[0][0, -1, :-1]
            require(np.isfinite(logits).all(), "Invalid translation logits")
            token = int(logits.argmax())
            if token == 0:
                break
            result.append(token)
        text = self.target.decode([self.lookup[t] for t in result[1:]]).strip()
        return text, len(result) == 49


def generate(questions, translate):
    """This boundary receives only original questions. Never translate an answer or a passage."""
    return [translate(q) for q in questions]


def components(rows):
    """Connected components include repeated questions across articles and vice versa."""
    parent = {int(r["id"]): int(r["id"]) for r in rows}
    require(len(parent) == len(rows), "Duplicate question ID")

    def find(x):
        while x != parent[x]:
            x = parent[x]
        return x

    seen = {}
    for r in rows:
        i = int(r["id"])
        for field in ("title", "context", "question_lang", "question_translated"):
            text = norm(r[field] or "")
            if text:
                attr = "question" if field.startswith("question") else field
                j = seen.setdefault((attr, text), i)
                a, b = find(i), find(j)
                parent[max(a, b)] = min(a, b)
    return [find(int(r["id"])) for r in rows]


def collect(key, forms, cap, ranked, docs, reader):
    """Freeze the search results first. One reader invocation per unique input within a case."""
    cache = {}
    spans = {}
    for engine in ("e5", "bm25"):
        for i, j in CROSSES:
            src = ranked[engine][i]
            if src is None or not forms[j]:
                continue
            fingerprint = (forms[j], src)
            if fingerprint not in cache:
                cache[fingerprint] = reader(forms[j], docs[src])
            spans[j, src] = [j, src, *cache[fingerprint]]
    return {
        "id": key,
        "translation": forms[1],
        "cap": cap,
        "ranked": ranked,
        "spans": list(spans.values()),
        "calls": len(cache),
    }


def summarize_row(row, rec, docs, group):
    """Emit anonymous categorical evidence only. No source text or translations."""
    require(int(row["id"]) == rec["id"], "Mismatched question")
    target = row["context"]
    ref = row["answer_pivot"]["text"][0]
    start = row["answer_pivot"]["answer_start"][0]
    exact = start >= 0 and target[start : start + len(ref)] == ref
    label = "exact" if exact else "moved" if ref.strip() in target else "absent"
    spans = {}
    for j, src, left, right in rec["spans"]:
        require(src in docs and 0 <= left < right <= len(docs[src]), "Bad span")
        require((j, src) not in spans, "Duplicate span")
        spans[j, src] = docs[src][left:right].strip()
    item = {
        "id": rec["id"],
        "group": group,
        "label": label,
        "cap": rec["cap"],
        "empty": not rec["translation"],
    }
    for engine, ids in rec["ranked"].items():
        codes = []
        for i, j in CROSSES:
            src = ids[i]
            if src is None:
                code = "N"
            elif docs[src] != target:
                code = "D"
            elif label == "absent":
                code = "?"
            elif j == 1 and not rec["translation"]:
                code = "S"
            else:
                code = "Y" if spans[j, src] == ref.strip() else "S"
            codes.append(code)
        item[engine] = "".join(codes)
    return item


def persist(path, data):
    if path.exists():
        require(
            json.loads(path.read_text(encoding="utf8")) == data,
            f"Preserve divergent {path.name} in a separate checkout",
        )
    else:
        write_json(path, data)


def run():
    import resource

    from .field_qa import Extractor
    from .models import Encoder

    rows = inputs()
    docs = {digest(r["context"]): r["context"] for r in rows}
    started = perf_counter()
    translator = Translator()
    encoder = Encoder()
    reader = Extractor()
    setup = perf_counter() - started
    timings = []

    def translate(q):
        t = perf_counter()
        result = translator(q)
        timings.append(perf_counter() - t)
        return result

    sw = [r["question_lang"] for r in rows]
    translated = generate(sw, translate)
    print("Translated", len(translated), "questions", flush=True)
    variants = [
        sw,
        [t for t, _ in translated],
        [r["question_translated"] for r in rows],
    ]
    rankings = [retrieve(encoder, queries, docs) for queries in variants]

    def one(k):
        forms = [queries[k] for queries in variants]
        ranked = {
            engine: [
                result[k][idx] if forms[j] else None
                for j, result in enumerate(rankings)
            ]
            for idx, engine in enumerate(("bm25", "e5"))
        }
        return collect(
            int(rows[k]["id"]), forms, translated[k][1], ranked, docs, reader
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        raw = list(pool.map(one, range(len(rows))))
    elapsed = perf_counter() - started
    persist(WORK / "events.json", raw)
    times = sorted(timings)
    stats = {
        "setup_s": round(setup, 3),
        "elapsed_s": round(elapsed, 3),
        "translator_ms": {
            str(p): round(times[math.ceil(p * len(times) / 100) - 1] * 1000, 3)
            for p in (50, 95)
        },
        "reader_workers": 2,
        "threads_per_session": 2,
        "span_calls": sum(r["calls"] for r in raw),
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "machine": platform.machine(),
        "system": platform.system(),
        "python": platform.python_version(),
    }
    write_json(WORK / "timing.json", stats)
    print("Raw predictions", sha(WORK / "events.json"), stats, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("fetch", "predict", "audit", "local"))
    stage = cli.parse_args().stage
    if stage == "fetch":
        inputs(fetch=True)
        print("AfriQA inputs verified")
    elif stage == "predict":
        run()
    elif stage == "local":
        from kipimo.__main__ import save
        from kipimo.report import render

        from .afriqa_audit import local_evidence

        details = local_evidence()
        private = WORK / "private.html"
        render(save("candidate"), save("repair"), private, local=details)
        print("Local only · contains raw dataset text and predictions", private)
    else:
        from .afriqa_audit import audit

        audit()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, IndexError, sqlite3.Error) as exc:
        print("INVALID", exc)
        raise SystemExit(3)
