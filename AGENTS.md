# Working in Kipimo Replay

- Run `python3 tools/verify.py` from the repository root. The expected candidate rejection is part of the test. The independent audit must agree.
- Keep the timetable fixture frozen as a calibration control. Develop new experiments in separate versioned data and policy profiles. Never tune on final confirmation labels.
- Preserve the separate SQL implementation. Keep generated evidence in `build/` and respect the offline, standard-library starter path.
- Update `docs/progress.md` with the last verified step, real blockers and a precise resume command. Keep hypothetical results separate from executed checks.
- For a full project build, use `.github/prompts/kipimo.prompt.md`. For a scoped change, read only the relevant contracts and tests.
