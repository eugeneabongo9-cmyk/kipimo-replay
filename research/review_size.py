"""Zero-error planning for an independent review. Never infer risk from a challenge set."""

import argparse
import json
import math


def plan(families=240, target=0.01, comparisons=2, alpha=0.05):
    """Bound a per-family failure probability only under independent representative trials."""
    if any(type(v) is not int or not 1 <= v <= 10**8 for v in (families, comparisons)):
        raise ValueError("Positive counts up to 100 million required")
    if any(type(v) not in (int, float) or not 1e-9 <= v < 1 for v in (target, alpha)):
        raise ValueError("Probabilities must lie in [1e-9,1)")
    log_tail = math.log(alpha / comparisons)
    minimum = math.ceil(log_tail / math.log1p(-target))
    return {
        "families_per_comparison": families,
        "target": target,
        "familywise_confidence": 1 - alpha,
        "comparisons": comparisons,
        "upper_if_zero_failures": -math.expm1(log_tail / families),
        "minimum_if_zero_failures": minimum,
        "additional_if_independent": max(0, minimum - families),
        "scope": "Hypothetical. Assume independent, representative families within each comparison. No observations, release verdict or paired power calculation.",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--families", type=int, default=240)
    cli.add_argument("--target", type=float, default=0.01)
    cli.add_argument("--comparisons", type=int, default=2)
    args = cli.parse_args()
    try:
        print(json.dumps(plan(args.families, args.target, args.comparisons), indent=2))
    except ValueError as err:
        cli.error(str(err))
