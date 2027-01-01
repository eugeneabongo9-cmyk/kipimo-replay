"""Cross-check Python against the exact compiled TypeScript bundled with the report."""

import argparse
import json
import subprocess
from dataclasses import asdict

from kipimo.service import CONFIG, demo
from research.assets import OUT, ROOT


def controls():
    for lang, kinds in CONFIG["grammar"].items():
        for intent, layouts in kinds.items():
            for template in layouts:
                q = template.format(trip="7401", route="26", stop="507", after="16:29")
                base = {
                    "language": lang,
                    "service_date": CONFIG["day"],
                    "snapshot_date": CONFIG["day"],
                    "trip": None,
                    "question": q,
                }
                for question in (
                    q,
                    q + "?",
                    q.upper(),
                    q.replace(" ", "   "),
                    q + " now",
                    q.replace("26", "#26"),
                    q + "??",
                    q.replace("26", "026"),
                    q.replace("507", "5077"),
                    q + "!",
                    q + "\n",
                    q.replace("26", "２６"),
                ):
                    yield {**base, "question": question}
                yield {**base, "snapshot_date": "20260414"}
                yield {**base, "trip": "7404"}
                yield {**base, "extra": True}
                if intent == "after":
                    for after in (
                        "00:00",
                        "16:29:00",
                        "16:29:01",
                        "17:02:29",
                        "17:02:30",
                        "24:12",
                        "47:59",
                        "48:00",
                        "09:70",
                        "9:00",
                    ):
                        yield {**base, "question": q.replace("16:29", after)}
                    yield {
                        **base,
                        "question": template.format(
                            after="08:29", route="8", stop="301"
                        ),
                    }


def check(archive=False):
    if archive:
        from research.service_day import day_table

        schedule = day_table()
        records = json.loads((OUT / "service-events.json").read_text())
        queries = [e["request"] for e in records.values()]
        config = {**CONFIG, "demo": [asdict(o) for o in schedule.by_id.values()]}
    else:
        config = CONFIG
        schedule = demo()
        queries = list(controls())
    script = """
      const {Resolver}=require('./explorer/index.js');
      const {config,queries}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
      const lookup=new Resolver(config);
      process.stdout.write(JSON.stringify(queries.map(q=>lookup.lookup(q))));
    """
    p = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        input=json.dumps({"config": config, "queries": queries}),
        text=True,
        capture_output=True,
        timeout=60,
        check=True,
    )
    actual = json.loads(p.stdout)
    if len(queries) < 400 or len(actual) != len(queries):
        raise ValueError("Incomplete resolver parity run")
    for i, (request, observed) in enumerate(zip(queries, actual, strict=True)):
        if observed != schedule.resolve(request):
            raise ValueError(f"Resolver disagreement at index {i}")
    print("PASS ·", len(queries), "Python and TypeScript responses identical")


def review_parity():
    from kipimo.review import minimum, upper

    cases = [
        (size, draws, limit)
        for size in [*range(32), 79, 213, 234, 1000, 10000]
        for draws in (
            range(size + 1) if size < 32 else [0, 1, size // 2, size - 1, size]
        )
        for limit in (0, 1, 4, 9)
    ]
    proc = subprocess.run(
        [
            "node",
            "-e",
            """
    const {Planner}=require('./explorer/index.js');
    const rows=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    process.stdout.write(JSON.stringify(rows.map(([s,d,l])=>[Planner.bound(s,d),Planner.minimum(s,l)])));
    """,
        ],
        cwd=ROOT,
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        check=True,
        timeout=45,
    )
    actual = json.loads(proc.stdout)
    for (size, draws, limit), out in zip(cases, actual, strict=True):
        if [upper(size, draws, 0), minimum(size, limit)] != out:
            raise ValueError(f"Review calculation differs at {size}, {draws}, {limit}")
    print("PASS ·", len(cases), "Python and TypeScript review calculations matched")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", action="store_true")
    check(cli.parse_args().archive)
    review_parity()
