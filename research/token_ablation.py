"""Cross language and route format on current-only schedules, with a fixed reader."""

from .assets import OUT, write_json
from .retrieval import BM25, tokens
from .scenarios import dataset


def normalize(text, mode):
    return " ".join(
        t
        for t in tokens(text)
        if mode == "base" or len(t) > 1 or (mode == "numbers" and t.isdecimal())
    )


def run():
    out = {}
    for lang in ("en", "sw"):
        queries, docs, _labels = dataset("evaluation", lang)
        groups = {}
        for mode in ("base", "strip", "numbers"):
            idx = BM25(
                (d.key, normalize(d.text, mode))
                for d in docs.values()
                if d.revision == 1
            )
            for typ, is_num in [("numeric", True), ("letter", False)]:
                answers = []
                for q in queries:
                    if q.route.isdecimal() != is_num:
                        continue
                    winner = docs[idx.search(normalize(q.text, mode), 1)[0][0]]
                    answers.append(winner.line == q.line and winner.route == q.route)
                groups.setdefault(typ, {})[mode] = {
                    "correct": sum(answers),
                    "n": len(answers),
                }
        out[lang] = groups
    write_json(OUT / "tokenization.json", out)
    print(out)


if __name__ == "__main__":
    run()
