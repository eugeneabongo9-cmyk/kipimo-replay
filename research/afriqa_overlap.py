"""Post-study overlap audit. Recreate prior TyDi cohorts without changing the test sample."""

import json

from .afriqa_run import WORK, inputs, require
from .assets import ROOT, write_json
from .field_qa import data
from .pilot import reserve
from .selective_run import norm, partition


def overlap(prior, current):
    out = {"prior_rows": len(prior), "current_rows": len(current)}
    for field, key in [
        ("question", "question_lang"),
        ("question", "question_translated"),
        ("title", "title"),
        ("context", "context"),
    ]:
        seen = {norm(n[field]) for n in prior} - {""}
        out[key] = sum(norm(n[key] or "") in seen for n in current)
    return out


if __name__ == "__main__":
    partitions = [
        *(items for _, items in data()),
        *partition().values(),
        *reserve().values(),
    ]
    result = overlap([r for block in partitions for r in block], inputs())
    write_json(WORK / "overlap.json", result)
    require(
        result == json.loads((ROOT / "evidence/afriqa-overlap.json").read_text()),
        "Overlap count changed",
    )
    print("PASS · overlap against prior TyDi studies", result)
