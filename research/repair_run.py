"""Reproduce the pinned Kiswahili reader study. No network except explicit fetch."""

import argparse
import json
import os
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from .afriqa_run import Translator, inputs, persist, require
from .assets import CACHE, OUT, ROOT, assets, check, sha, write_json
from .field_qa import digest, retrieve
from .selective_run import norm

PLAN = ROOT / "research/repair_protocol.json"
EXTRA = ROOT / "research/repair_assets.json"
LOCKS = {
    PLAN: "bfdf246dbe9d2971c47c9daea417030ff8b1e5de091d09151dd36b23f63c33f2",
    EXTRA: "0231acd686b23377a666f163aee77f101c1c35fca8adecda477176325e77e828",
}
DEV = "queries.afriqa.swa.en.dev.json"
WORK = OUT / "repair-study"


def lock():
    require(all(sha(p) == s for p, s in LOCKS.items()), "Repair protocol changed")
    return json.loads(PLAN.read_text())


def prepare(fetch=False):
    lock()
    for name, config in json.loads(EXTRA.read_text()).items():
        path = CACHE / name
        if fetch and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                p = Path(tmp) / "asset"
                with (
                    urllib.request.urlopen(config["url"], timeout=240) as src,
                    p.open("wb") as dst,
                ):
                    while chunk := src.read(1048576):
                        dst.write(chunk)
                        require(dst.tell() <= config["bytes"], "Oversize input")
                check(p, config)
                os.replace(p, path)
        check(path, config)
    if fetch:
        from .selective_run import fetch_train

        assets("tydi", download=True)
        fetch_train()
    return inputs(fetch)


def distinct(rows, retired):
    """Greedy lexical screen against the retired set and earlier accepted pairs."""
    previous = [set(norm(x).split()) for x in retired]
    for row in rows:
        pair = [
            set(norm(row[key]).split()) for key in ("question", "translated_question")
        ]
        require(all(pair), "Empty development question")
        if any(9 * len(u & v) >= 4 * (len(u) + len(v)) for u in pair for v in previous):
            continue
        previous.extend(pair)
        yield row


def select(archive):
    from .field_qa import data
    from .pilot import reserve
    from .selective_run import partition

    plan = lock()["dev"]
    old = [
        r["question"]
        for block in [
            *(items for _, items in data()),
            *partition().values(),
            *reserve().values(),
        ]
        for r in block
    ]
    require(len(old) == plan["prior"], "Wrong TyDi inventory")
    old.extend(r[k] for r in archive for k in ["question_lang", "question_translated"])
    rows = [
        json.loads(line)
        for line in (CACHE / DEV).read_text(encoding="utf8").splitlines()
    ]
    require(
        len(rows) == len({r["id"] for r in rows}) == plan["raw"]
        and all(
            r["split"] == "dev"
            and r["lang"] == "swa"
            and r["translation_type"] == "human_translation"
            for r in rows
        ),
        "Wrong development set",
    )
    kept = list(distinct(rows, old))
    require(len(kept) == plan["kept"], "Overlap screen changed")
    return kept


class NLLB:
    """Batched greedy decoding with immutable cross-attention keys and values."""

    def __init__(self):
        from tokenizers import Tokenizer

        from .models import session

        base = CACHE / "nllb"
        self.tok = Tokenizer.from_file(str(base / "tokenizer.json"))
        require(
            [self.tok.token_to_id(s) for s in ("swh_Latn", "eng_Latn", "</s>", "<pad>")]
            == [256168, 256047, 2, 1],
            "Bad language configuration",
        )
        self.encoder = session(base / "encoder_model_quantized.onnx")
        self.decoder = session(base / "decoder_model_merged_quantized.onnx")
        self.outputs = [item.name for item in self.decoder.get_outputs()]

    def batch(self, questions):
        import numpy as np

        sequences = [
            [256168, *self.tok.encode(q, add_special_tokens=False).ids, 2]
            for q in questions
        ]
        b = len(sequences)
        require(
            0 < b <= 8 and all(2 < len(s) <= 512 for s in sequences), "Bad NLLB batch"
        )
        ids = np.full((b, max(map(len, sequences))), 1, dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, seq in enumerate(sequences):
            ids[i, : len(seq)] = seq
            mask[i, : len(seq)] = 1
        states = self.encoder.run(
            ["last_hidden_state"], {"input_ids": ids, "attention_mask": mask}
        )[0]
        feed = {
            i.name: np.empty((b, 16, 0, 64), dtype=np.float32)
            for i in self.decoder.get_inputs()
            if i.name.startswith("past_key_values.")
        }
        feed.update(
            encoder_attention_mask=mask,
            encoder_hidden_states=states,
            input_ids=np.array([[2, 256047]] * b, dtype=np.int64),
        )
        tokens = [[] for _ in range(b)]
        finished = np.zeros(b, dtype=bool)
        for step in range(48):
            feed["use_cache_branch"] = np.array([step > 0], dtype=bool)
            result = self.decoder.run(None, feed)
            logits = result[0][:, -1, :]
            require(np.isfinite(logits).all(), "Nonfinite NLLB logits")
            logits[:, 1] = -np.inf
            nxt = logits.argmax(axis=1).astype(np.int64)
            nxt[finished] = 2
            finished |= nxt == 2
            for i, token in enumerate(nxt):
                if not finished[i]:
                    tokens[i].append(int(token))
            if finished.all():
                break
            feed["input_ids"] = nxt[:, None]
            for key, value in zip(self.outputs[1:], result[1:], strict=True):
                if not step or ".decoder." in key:
                    feed[key.replace("present.", "past_key_values.")] = value
        return [
            (self.tok.decode(t, skip_special_tokens=True).strip(), len(t) == 48)
            for t in tokens
        ]


def forms(sw, opus, nllb):
    return [
        opus,
        nllb,
        (opus + " " + sw) if opus else "",
        (nllb + " " + sw) if nllb else "",
    ]


def translate(questions, method, model):
    """This boundary receives no references, IDs or contexts."""
    if method == "opus":
        return [model(q) for q in questions]
    return [
        pair
        for k in range(0, len(questions), 8)
        for pair in model.batch(questions[k : k + 8])
    ]


def predict():
    import resource

    from .field_qa import Extractor
    from .models import Encoder

    archive = prepare()
    dev = select(archive)
    sets = {
        "dev": [r["question"] for r in dev],
        "replay": [r["question_lang"] for r in archive],
    }
    output = {
        k: [{"id": int(r["id"])} for r in rows]
        for k, rows in (("dev", dev), ("replay", archive))
    }
    clock = perf_counter()
    elapsed = {}
    for method, cls in (("opus", Translator), ("nllb", NLLB)):
        start = perf_counter()
        model = cls()
        elapsed[method + "_setup"] = round(perf_counter() - start, 3)
        for key, questions in sets.items():
            start = perf_counter()
            results = translate(questions, method, model)
            for ev, (translation, cap) in zip(output[key], results, strict=True):
                ev[method] = translation
                ev[method + "_cap"] = cap
            elapsed[method + "_" + key] = round(perf_counter() - start, 3)
            print(
                method, key, len(results), elapsed[method + "_" + key], "s", flush=True
            )
        del model
    start = perf_counter()
    docs = {digest(r["context"]): r["context"] for r in archive}
    ranked = retrieve(Encoder(), sets["replay"], docs)
    reader = Extractor()

    def one(item):
        ev, sw, (_, key) = item
        ev["src"] = key
        ev["spans"] = [
            reader(form, docs[key]) if form else None
            for form in forms(sw, ev["opus"], ev["nllb"])
        ]

    with ThreadPoolExecutor(max_workers=2) as workers:
        list(
            workers.map(one, zip(output["replay"], sets["replay"], ranked, strict=True))
        )
    elapsed["search_and_read"] = round(perf_counter() - start, 3)
    elapsed["total"] = round(perf_counter() - clock, 3)
    persist(WORK / "events.json", output)
    stats = {
        "seconds": elapsed,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    write_json(WORK / "timing.json", stats)
    print("Predictions", sha(WORK / "events.json"), stats, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["fetch", "predict", "audit", "local"])
    stage = cli.parse_args().stage
    if stage == "fetch":
        prepare(True)
        print("Repair inputs verified")
    elif stage == "predict":
        predict()
    else:
        from .repair_audit import audit

        audit(local=stage == "local")


if __name__ == "__main__":
    main()
