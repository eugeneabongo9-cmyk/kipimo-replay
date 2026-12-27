"""Decision rules for paired language and coverage bounds."""

import math

from .assets import PROTOCOL


def decide(
    bounds,
    *,
    families,
    power,
    p95_ms,
    verified,
    critical=False,
    reviewed=False,
    unstable=False,
):
    p = PROTOCOL

    def number(x):
        return type(x) is int or (type(x) is float and math.isfinite(x))

    if (
        not isinstance(bounds, dict)
        or set(bounds) != set(p["metrics"])
        or any(type(b) is not bool for b in (reviewed, critical, verified, unstable))
        or not verified
        or type(families) is not int
        or families < 1
    ):
        return "INVALID"
    if any(
        not isinstance(x, (list, tuple))
        or len(x) != 2
        or not all(number(y) for y in x)
        or not -1 <= x[0] <= x[1] <= 1
        for x in bounds.values()
    ):
        return "INVALID"
    if p95_ms is not None and (not number(p95_ms) or p95_ms < 0):
        return "INVALID"
    if power is not None and (not number(power) or not 0 <= power <= 1):
        return "INVALID"
    if critical or (p95_ms is not None and p95_ms > p["max_p95_ms"]):
        return "BLOCK"
    floors = dict(zip(p["metrics"], p["floors"]))
    if any(bounds[k][1] < v for k, v in floors.items()):
        return "BLOCK"
    if (
        unstable
        or not reviewed
        or families < p["min_families"]
        or power is None
        or power < p["power_target"]
        or p95_ms is None
    ):
        return "HOLD"
    if any(bounds[k][0] < v for k, v in floors.items()):
        return "HOLD"
    return "PASS"


def paired(rows):
    import numpy as np

    p = PROTOCOL
    by_family = {}
    seen = set()
    for r in rows:
        key = r["family"], r["lang"], r["route"]
        if key in seen:
            raise ValueError("Duplicate matched case")
        seen.add(key)
        by_family.setdefault(r["family"], {}).setdefault(r["lang"], []).append(r)
    values = []
    for f, pair in sorted(by_family.items()):
        if set(pair) != set(p["languages"]):
            raise ValueError("Missing translation")
        successes = []
        coverage = []
        for lang in p["languages"]:
            cases = pair[lang]
            if {x["route"] for x in cases} != {"1", "2", "A", "B"}:
                raise ValueError("Missing route")
            valid = [x for x in cases if x["answerable"]]
            if not valid:
                raise ValueError("No answerable cases")
            successes.append(
                sum(int(x["11"]) - int(x["00"]) for x in cases) / len(cases)
            )
            coverage.append(
                sum(int(x["answered11"]) - int(x["answered00"]) for x in valid)
                / len(valid)
            )
        values.append([sum(successes) / 2, *successes, *coverage])
    if len(values) < 2:
        raise ValueError("Insufficient pairs")
    values = np.array(values)
    sample = np.random.default_rng(p["seed"]).integers(
        len(values), size=(p["draws"], len(values))
    )
    draws = values[sample].mean(axis=1)
    alpha = p["alpha"] / (2 * len(p["metrics"]))
    quantiles = np.quantile(draws, [alpha, 1 - alpha], axis=0)
    return {
        "families": len(values),
        "bounds": dict(zip(p["metrics"], quantiles.T.tolist())),
        "delta": dict(zip(p["metrics"], values.mean(axis=0).tolist())),
        "unstable": bool((values.std(axis=0) < 1e-10).any()),
    }


def diagnostic(n):
    """An illustrative, not achieved, design-power calculation. One family is one draw."""
    from statistics import NormalDist

    import numpy as np

    rng = np.random.default_rng(PROTOCOL["seed"])
    z = NormalDist().inv_cdf(1 - PROTOCOL["alpha"] / (2 * len(PROTOCOL["metrics"])))
    samples = rng.choice([-1.0, 0.0, 1.0], size=(2000, n), p=[0.1, 0.8, 0.1])
    width = z * samples.std(axis=1, ddof=1) / math.sqrt(n)
    lower = samples.mean(axis=1) - width
    return {
        "null_gain_power_at_macro_floor": float(
            (lower >= PROTOCOL["floors"][0]).mean()
        ),
        "normal_interval_coverage_at_null": float(
            (np.abs(samples.mean(axis=1)) <= width).mean()
        ),
        "simulations": 2000,
    }
