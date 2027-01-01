# How many changed answers should we review?

A support lead has a ranked list of changed answers. The first checks catch obvious problems. What can the lead say about the rest? Kipimo reviews every priority case, then draws a fixed random sample from each remaining group. The output separates losses found from a 95% upper confidence bound on losses still unseen. Any observed loss blocks the change. A clean review stays on hold.

[Audit planner](replay.html) · [Study plan](../research/review_protocol.json) · [Measured comparisons](../evidence/review-audit.json) · [Code](../kipimo/review.py) · [Independent recount](../research/review_audit.py)

## Try the same budget two ways

Download the report and open it locally, or run `python3 -m kipimo demo` and open `build/replay.html`. The **Audit planner** starts with the Kiswahili reader comparison. The old and new systems produced English answers from the same passages. A loss means a previously exact, supported answer stopped matching. This definition does not measure a person's experience.

1. Keep the default limit of four and the largest margin drop order. Of 237 changes, 24 get priority. They include two losses. The next 96 in order find none of the remaining four.
2. A uniform draw of 96 from the 213 remaining changes would have a **91.1%** chance of catching at least one of those four. The upper bound after a clean draw would still be four. Click **Inspect the ranked cases** to see the misses.
3. Choose **English** for a counterexample. The next 105 ranked changes find seven additional losses. Sampling 105 at random would find 4.04 on average. Ranking helps people discover failures quickly. Random selection lets people measure uncertainty about the unchecked cases.
4. Set the English slider to 40. If those random checks were clean the upper bound would be 15. Select **Use minimum** to return to 105. Configure the design before review. Changing sample size in response to what reviewers discover invalidates the fixed-sample interpretation.

### Equal additional work

The first 10% of changed cases (rounded up) are targeted. For the remaining cases the table compares continuing down the ranking with a uniform draw of the same size. Only the ranked counts are observed. Random columns are exact design calculations rounded for display, conditional on all archived labels. No human audit or new model inference took place.

| Task and order | Priority losses | Left after priority | Extra checks | Extra ranked losses | Expected random losses | Chance of ≥1 at random |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English, margin drop | 4/27 | 9 | 105 | 7 | 4.04 | 99.59% |
| English, strongest original | 4/27 | 9 | 105 | 8 | 4.04 | 99.59% |
| English, weakest new | 0/27 | 13 | 105 | 8 | 5.83 | 99.97% |
| Kiswahili, margin drop | 2/24 | 4 | 96 | 0 | 1.80 | 91.11% |
| Kiswahili, strongest original | 2/24 | 4 | 96 | 2 | 1.80 | 91.11% |
| Kiswahili, weakest new | 0/24 | 6 | 96 | 3 | 2.70 | 97.41% |

These are retrospective examples on [previously examined data](priority.md). Language, corpus and task differ. There is no language effect estimate. The full replays still block both replacements, with 13 and six losses respectively. The four-loss planning limit illustrates a tradeoff. It grants no permission to ship.

## Run a review with your own case IDs

Use Python 3.10+ with its standard library. Keep the paired responses, rubric, references and ID mapping in your existing private review system. A single fixed batch represents one release comparison. Document the versions and inclusion rules next to it. Choose disjoint groups before looking at the outcomes. Avoid aliases that identify customers or employees.

**Prepare the frame.** The [example CSV](../examples/review.csv) uses three columns called `group,id,priority`. Set priority to 1 for a mandatory check and 0 for an ordinary case. The importer groups rows, preserving the order within each priority class. One case belongs to one group only. IDs are unique within a group. Alias names start with a lowercase ASCII letter and allow lowercase letters, numbers, underscores and hyphens up to 32 characters. IDs must be canonical integers between 0 and 2^52 - 1. Each file is limited to 4 MB. The complete batch can have up to 10,000 cases and 20 groups.

```sh
mkdir -p build
python3 -m kipimo.review from-csv examples/review.csv --batch support-trial --limit 1 > build/frame.json
python3 -m kipimo.review plan build/frame.json build/round-01
```

Alternatively start with the planner export or [custom JSON example](../examples/review.json). The first `targeted` IDs in each group form the priority list. Set `random` to a fixed count or `"auto"` for the minimum that can meet `limit` if the random sample is clean. A group with no random draws keeps its entire unreviewed count as the upper bound. An empty assignment cannot be issued. A custom budget can exceed the minimum or leave the design underpowered.

**Freeze one draw.** Keep the printed plan fingerprint in a trusted, independent record before review. Freeze the frame and plan. The command refuses to overwrite an existing review directory. Send only the local `review.html` form to the assigned reviewer through the team's approved channel, or use `ratings.json` with its original order. The form contains IDs, group aliases and a plan fingerprint. It hides rank, selection class and reference labels.

**Judge the cases.** Compare the two versions against identical criteria. Mark a loss only where the old answer was correct and the new one fails. Cases where both versions fail still deserve separate quality work. Leave uncertain cases open until adjudicated. The form saves nothing between sessions. Complete it and export before closing the tab. A team using multiple reviewers must reconcile disagreements into a single approved set of judgments.

**Verify.** Substitute the downloaded filename and the original fingerprint for the two uppercase values below. The fingerprint printed by the planning command must come from the independent record. The verifier checks every assigned group and ID in sequence, replays each draw and rejects missing, extra, reordered and unresolved cases.

```sh
python3 -m kipimo.review verify build/frame.json build/round-01/plan.json JUDGMENTS.json --pin PIN
```

Add `--markdown` for a private job summary. It lists group names, aggregate counts and fingerprints. Keep names and small-group results private. For automated use preserve the exit code and record stdout. A successful file conversion or plan creation returns 0. Verification itself never authorizes deployment.

| Exit | Meaning | Response |
| ---: | --- | --- |
| 2 | BLOCK | Investigate every observed regression and preserve it as a test |
| 3 | INVALID | Resolve missing or changed evidence without redrawing the batch |
| 4 | HOLD | Inspect the remaining uncertainty and full replay before deciding |

A verified plan binds a set of IDs to a recorded draw. It cannot verify that the source inventory was complete, the first draw was retained, judgments were honest, the trace text was unchanged, or the reviewer had authority. The output includes a separate ratings digest for recording the final artifact. File fingerprints are not signatures. Use an independent custodian for the initial plan, reviewer identity, access policy and approved results. The public demo uses file-order IDs from the v7 queue, which can differ from original AfriQA IDs.

## Why the bound works

Fix a group with N changes left after all priority cases are set aside. Draw n cases uniformly without replacement from these N using a partial Fisher-Yates shuffle and fresh system randomness. The plan records the offsets so verification can reconstruct the selection. With K unknown losses in the remainder, the number X drawn follows a hypergeometric distribution. Priority outcomes never enter X.

For g groups, let a = 0.05/g. At the single agreed checkpoint with x losses sampled, keep the largest feasible K for which P(X ≤ x given N,K,n) > a. Subtract x to obtain an upper confidence bound on losses still unseen. The implementation uses integer arithmetic, including exact ties. Bonferroni protects all prespecified groups together at 95% or better without requiring group independence. Summing their bounds is conservative. A complete census has zero unseen cases.

For a desired bound L after zero hits, choose the smallest n with C(N - n, L + 1) / C(N, L + 1) ≤ a. If L ≥ N the minimum is zero. For one group and N = 20, checking 19 with zero losses gives an upper bound of zero at the exact 5% boundary. A single hidden loss still has a 1 in 20 chance of escaping that procedure. A confidence bound of zero is not proof that zero losses remain.

The planner shows a single group. The command line jointly protects every listed group. The two historical tasks each illustrate a standalone design. The same 95% statement does not extend across multiple redesigns, future releases, unobserved traffic, early stopping or mislabeled cases. Use a census for mandatory coverage.

## Reproduce or challenge the comparison

```sh
python3 -m research.review_audit
python3 -m research.review_audit --rebuild
cmp evidence/review-audit.json build/review-audit.json
python3 -m unittest discover -s tests -p test_review.py
python3 tools/verify.py
```

The verification suite checks 24 designs across two cohorts, three ranking orders and four tolerances. SQLite recounts loss positions from the original paired codes. A separate product of conditional probabilities checks both sides of each discrete cutoff. Tests enumerate every subset, sample size and true loss count in populations up to ten. Tests also challenge duplicated IDs, altered pins, malformed files and the maximum batch. The UI and Python comparison runs through `npm run build`.

## Design references

- [Langfuse's operating example](https://langfuse.com/blog/2026-07-16-steal-our-eval-setup) describes separate flagged and ordinary conversation queues. [Intercom's monitoring workflow](https://www.intercom.com/help/en/articles/13584513-monitors-explained) documents targeted and random sampling for support teams. These are practical examples, not evidence of demand for Kipimo.
- [Braintrust's CI documentation](https://docs.braintrust.dev/evaluate/run-in-ci) describes regression checks and job outputs. Kipimo emits aggregate summaries for a team to review alongside existing checks.
- [Wang, exact hypergeometric intervals](https://corescholar.libraries.wright.edu/math/299/) and [finite-population auditing, section 3.2.1](https://www.mdpi.com/2227-7390/14/18/3427) motivate the fixed-checkpoint inverse bound. Kipimo makes no sequential stopping claim. [NIST's Bonferroni discussion](https://www.itl.nist.gov/div898/handbook/prc/section4/prc463.htm) explains the joint coverage argument.

**Next test.** Freeze a fresh, authorized batch of support cases, both methods, the review budget, language groups and escalation rules before labels. Compare against the team's usual queue at equal reviewer minutes. Use independently adjudicated outcomes for the entire batch, count missed severe regressions and measure setup time. Abandon the extra workflow if the existing process catches as many consequential failures at lower effort.
