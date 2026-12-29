"""Stress-test one binary coverage endpoint. No QA data or decisions change."""

import argparse
import json
import math
import random
from functools import lru_cache
from pathlib import Path

SEED = 41230
REPEATS = 5000
# Five endpoints share 5% familywise alpha. Each equal tail has mass 1 / 200.
TAIL = 200


def masses(n, a, b):
    """Integer numerators of P(K=k) for independent trials with probability a/b."""
    return [math.comb(n, k) * a**k * (b - a) ** (n - k) for k in range(n + 1)]


@lru_cache(maxsize=2)
def quantiles(n):
    """Limit of percentile resampling with unlimited draws. Endpoints are counts."""
    endpoints = []
    total = n**n
    for observed in range(n + 1):
        low = None
        acc = 0
        for k, m in enumerate(masses(n, observed, n)):
            acc += m
            if low is None and acc * TAIL >= total:
                low = k
            if acc * TAIL >= (TAIL - 1) * total:
                endpoints.append((low, k))
                break
    return endpoints


def inclusion(n, pct):
    """Determine which observations include a given probability under each method."""
    if (
        type(n) is not int
        or not 1 <= n <= 300
        or type(pct) is not int
        or not 0 <= pct <= 100
    ):
        raise ValueError("Expected 1 to 300 trials and an integer percent")
    weights = masses(n, pct, 100)
    total = 100**n
    lower = 0
    observed = []
    for (lo, hi), w in zip(quantiles(n), weights, strict=True):
        # Exact equal-tailed binomial interval by test inversion, endpoints included.
        upper = total - lower
        lower += w
        exact = TAIL * min(lower, upper) >= total
        percentile = 100 * lo <= n * pct <= 100 * hi
        observed.append((percentile, exact))
    return observed, weights


def check(n, pct):
    outcomes, weights = inclusion(n, pct)
    probabilities = [
        sum(w for w, row in zip(weights, outcomes, strict=True) if row[i]) / 100**n
        for i in (0, 1)
    ]
    if probabilities[1] < 0.99:
        raise ValueError("Exact interval missed required coverage")
    rng = random.Random(SEED + n * 101 + pct)
    samples = [0, 0]
    p = pct / 100
    for _ in range(REPEATS):
        successes = sum(rng.random() < p for _ in range(n))
        for i, covered in enumerate(outcomes[successes]):
            samples[i] += int(covered)
    result = {}
    for i, method in enumerate(("percentile", "exact_binomial")):
        if abs(samples[i] / REPEATS - probabilities[i]) > 0.03:
            raise ValueError("Resampling frequency disagrees with enumeration")
        result[method] = {"enumerated": round(probabilities[i], 6), "hits": samples[i]}
    return result


def study():
    return {
        "assumption": "Independent Bernoulli families. One intact answer-coverage endpoint only. No product decision.",
        "nominal": 0.99,
        "base_seed": SEED,
        "repeats": REPEATS,
        "rows": [
            {"n": n, "true_answer_rate_pct": pct, **check(n, pct)}
            for n in (75, 225)
            for pct in (50, 75, 90, 95, 97, 99)
        ],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    result = study()
    if cli.parse_args().verify:
        snapshot = Path(__file__).resolve().parents[1] / "evidence/intervals.json"
        if result != json.loads(snapshot.read_text()):
            raise SystemExit("Interval stress test disagrees with snapshot")
        print("PASS · interval stress test")
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
