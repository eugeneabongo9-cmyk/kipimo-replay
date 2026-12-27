# Project status

The offline fixture is implemented. It demonstrates paired replay, a per-language rule, a corrected tokenizer and an unresolved boarding-time mistake. The CLI, audit, negative controls, local report and reproducibility script run without external services.

Regenerate the current evidence with `python3 tools/verify.py`. The run manifest contains checksums for the exact source files tested. GitHub-hosted CI must be verified against an actual workflow run. The starter has no claimed remote CI result.

**Next experiment** · Build M1 as a separate retrieval study. Begin with the BM25 baseline, a tiny hand-scored ranking fixture and a local evaluation adapter. Keep the existing 16 timetable questions frozen. Test the value of removing single-character terms before promoting that tokenizer.

**Pending** · Public retrieval runs, supervised training, independent bilingual QA labels, model and tool evaluation, statistical confirmation, production budgets and accelerator measurements.
