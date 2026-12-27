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


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", action="store_true")
    check(cli.parse_args().archive)
