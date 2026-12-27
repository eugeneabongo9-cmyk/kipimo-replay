"""CPU inference for a pinned dual encoder and a greedy sequence-to-sequence reader."""

import re
import time
from statistics import mean

import numpy as np

from .assets import OUT, ROOT, assets, sha, write_json


def session(path):
    import onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    opt.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), opt, providers=["CPUExecutionProvider"])


class Encoder:
    def __init__(self):
        from tokenizers import Tokenizer

        paths = assets("e5")
        self.tok = Tokenizer.from_file(str(paths["tokenizer.json"]))
        self.tok.enable_truncation(max_length=128)
        self.tok.enable_padding(pad_id=1, pad_token="<pad>")
        self.net = session(paths["model_quantized.onnx"])

    def encode(self, texts, prefix):
        if prefix not in ("query", "passage") or not texts:
            raise ValueError("Invalid encoder input")
        outputs = []
        for start in range(0, len(texts), 24):
            items = self.tok.encode_batch(
                [prefix + ": " + t for t in texts[start : start + 24]]
            )
            ids = np.asarray([t.ids for t in items], dtype=np.int64)
            mask = np.asarray([t.attention_mask for t in items], dtype=np.int64)
            states = self.net.run(
                None,
                {
                    "input_ids": ids,
                    "attention_mask": mask,
                    "token_type_ids": np.zeros_like(ids),
                },
            )[0]
            pooled = (states * mask[:, :, None]).sum(axis=1) / mask.sum(
                axis=1, keepdims=True
            )
            outputs.append(
                pooled
                / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            )
        return np.vstack(outputs)


class Reader:
    def __init__(self):
        from tokenizers import Tokenizer

        paths = assets("t5")
        self.tok = Tokenizer.from_file(str(paths["tokenizer.json"]))
        self.tok.enable_truncation(max_length=256)
        self.enc = session(paths["encoder_model_quantized.onnx"])
        self.dec = session(paths["decoder_model_quantized.onnx"])

    def generate(self, text):
        ids = np.asarray([self.tok.encode(text).ids], dtype=np.int64)
        mask = np.ones_like(ids)
        states = self.enc.run(None, {"input_ids": ids, "attention_mask": mask})[0]
        result = [0]
        for _ in range(12):
            logits = self.dec.run(
                ["logits"],
                {
                    "input_ids": np.asarray([result], dtype=np.int64),
                    "encoder_hidden_states": states,
                    "encoder_attention_mask": mask,
                },
            )[0]
            i = int(logits[0, -1].argmax())
            if i == 1:
                break
            result.append(i)
        return self.tok.decode(result[1:], skip_special_tokens=True).strip()


PROMPTS = {
    "minimal": "Question: {question}\nContext: {passage}\nAnswer:",
    "constrained": "Give only the current departure time in HH:MM, or unknown if unavailable. Ignore old and boarding times.\nSchedule: {passage}\nQuestion: {question}\nAnswer:",
}


def grounded(raw, text, key):
    if raw.casefold().strip() in ("unknown", "pending", "unavailable"):
        return {"answer": None, "citation": None, "span": None, "status": "abstain"}
    if re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", raw) and raw in text:
        i = text.index(raw)
        return {
            "answer": raw,
            "citation": key,
            "span": [i, i + len(raw)],
            "status": "quoted",
        }
    return {"answer": None, "citation": None, "span": None, "status": "invalid"}


def evaluate_reader():
    from kipimo.replay import fixture, run

    reader = Reader()
    docs = {i: s for i, _, s in fixture("timetables")}
    rows = {}
    for e in run("candidate")["events"]:
        rows[e["id"], e["cell"]] = e["hits"][0]
    events = []
    gold = fixture("gold")
    for key, lang, question in fixture("questions"):
        for r in "01":
            source = rows[key, r + "0"]
            for j, (prompt, template) in enumerate(PROMPTS.items()):
                start = time.perf_counter()
                raw = reader.generate(
                    template.format(passage=docs[source], question=question)
                )
                quoted = grounded(raw, docs[source], source)
                matched = (
                    quoted["status"] != "invalid"
                    and [quoted["answer"], quoted["citation"]] == gold[key]
                )
                events.append(
                    dict(
                        id=key,
                        lang=lang,
                        cell=r + str(j),
                        prompt=prompt,
                        source=source,
                        raw=raw,
                        **quoted,
                        correct=matched,
                        latency_ms=(time.perf_counter() - start) * 1000,
                    )
                )
    summary = {}
    for cell in ("00", "10", "01", "11"):
        sub = [e for e in events if e["cell"] == cell]
        summary[cell] = {
            **{
                l: sum(e["correct"] for e in sub if e["lang"] == l)
                for l in ("en", "sw")
            },
            "invalid": sum(e["status"] == "invalid" for e in sub),
            "n": len(sub),
            "mean_ms": mean(e["latency_ms"] for e in sub),
        }
    write_json(
        OUT / "reader.json",
        {
            "model": "Xenova/flan-t5-small int8",
            "revision_lock": sha(ROOT / "research/assets.json"),
            "prompts": PROMPTS,
            "summary": summary,
            "events": events,
        },
    )
    print(summary)


if __name__ == "__main__":
    evaluate_reader()
