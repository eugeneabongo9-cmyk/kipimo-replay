# Kipimo Replay

**Would you ship an update that gets two more questions right overall but breaks two Kiswahili routes?**

This repository contains a working, offline demonstration and a build prompt for a larger multilingual AI evaluation project. The starter crosses two search settings with two answer readers on the same fictional rail schedules. It isolates a regression, tests a repair and keeps an unresolved failure visible.

## Run it

Use Python 3.10 or newer with SQLite support. The starter uses the standard library. No keys, downloads or GPU are needed.

```sh
python3 -m kipimo demo
```

Open `build/replay.html` in a browser. Start with **SW-02**, switch to **Repair**, then choose **EN-08**. The report includes the full build prompt. On Windows, use `py -3` in place of `python3` if appropriate.

### What the checks establish

| Configuration | English | Kiswahili | Total |
| --- | ---: | ---: | ---: |
| Original search and reader | 3/8 | 8/8 | 11/16 |
| Changed search only | 3/8 | 6/8 | 9/16 |
| Changed reader only | 7/8 | 8/8 | 15/16 |
| Both changes | 7/8 | 6/8 | 13/16 |
| Repaired search with the changed reader | 7/8 | 8/8 | 15/16 |

The updated reader prefers a clock value marked “Now.” It recovers four English answers. A new tokenizer removes all one-character terms, so route 1 and route 2 become indistinguishable on two Kiswahili questions. Document ID breaks the tie. Preserving single digits restores both answers. EN-08 still reports boarding time as departure time.

The simple fixture policy blocks any decrease in the number of correct responses per language. A correct response is an exact time with its supporting document, or abstention with no citation when the timetable gives no time. The eight examples per language are authored controls. They confound language with route format and cannot estimate real-world language disparities.

**Engineering decision.** On this fixture, the reader-only change ties the repaired combination and requires fewer changes. Prefer the reader-only patch until separate evidence shows that filtering other single-character tokens helps. The full research decision remains unassessed.

## Verify from the repository root

```sh
python3 tools/verify.py
```

The verifier runs 20 tests, both controls, independent SQL audits, and an intentionally corrupted trace. It repeats them with a different hash seed from an isolated source copy. It compares the JSON and HTML bytes, then writes `build/verification.json`. A clean copy shares the host interpreter and SQLite. Hosted CI is a separate check.

| Command | Expected exit | Meaning |
| --- | ---: | --- |
| `python3 -m kipimo demo` | 0 | Generate the two reports and evidence browser |
| `python3 -m kipimo gate candidate` | 2 | Required rejection of the seeded regression |
| `python3 -m kipimo gate repair` | 0 | No language loses fixture successes |
| `python3 -m kipimo.audit candidate build/candidate.json` | 0 | SQL and the hand-counted control agree with the rejection |
| `python3 -m kipimo.audit repair build/repair.json` | 0 | The repair evidence is consistent |
| Audit a trace with one event removed | 3 | Invalid evidence blocks the comparison |

The CI workflow runs the fixture checks on pushes and pull requests in a repository with Actions enabled. It does not automatically evaluate an arbitrary model changed by a PR. The next milestones add model adapters and a separate research policy.

## How to build the full project

In a new repository, put the contents of this folder at the project root, including `.github`. In a populated repository, use a feature branch and preserve existing instructions and CI. The [full prompt](.github/prompts/kipimo.prompt.md) also works alone. A repository-aware coding agent must be given the prompt and access to the intended checkout. A Markdown file alone does not launch an agent.

Paste the prompt directly or use this short instruction when the files are present.

> Read .github/prompts/kipimo.prompt.md. Run the starter verification first. Preserve the bad candidate as a negative control. Implement the next unverified milestone in this checkout, apply both verification loops and continue through feasible work. Cite the actual commands and artifacts behind each result.

## Evidence map

| Path | Purpose |
| --- | --- |
| [Research and design notes](docs/research.md) | Role requirements, prior work, language choices and sources |
| [Experiment protocol](docs/protocol.md) | Scoring, limitations and the next falsifiable experiment |
| [Questions](fixtures/questions.json), [corpus](fixtures/timetables.json), [gold](fixtures/gold.json) | Inputs, source texts and independent labels |
| [Replay engine](kipimo/replay.py) | Tokenization, ranking, reading and paired scoring |
| [Audit](kipimo/audit.py) and [SQL](kipimo/audit.sql) | Independent recount, consistency checks and control values |
| [Tests](tests/test_controls.py) and [verifier](tools/verify.py) | Positive controls, deliberate errors and reproducibility |
| [Actions workflow](.github/workflows/controls.yml) | Read-only CI checks for this fixture |
| [Progress](docs/progress.md) | Scope boundary and next command |

The starter uses lexical ranking and deterministic rules. Real-data evaluation, model training, a tool-using agent, a typed explorer and accelerated inference benchmarks remain research milestones. No performance, deployment or hiring claims follow from the starter.
