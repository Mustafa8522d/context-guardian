# Contributing

Contributions from humans and coding agents are welcome. Keep changes small, tested, and free of third-party runtime dependencies.

## Project invariants

- **Standard library only:** Every script in `scripts/` must run on Python 3.10+ with no external `pip` packages.
- **Compact `SKILL.md`:** Keep `SKILL.md` under 90 lines. This is enforced by `tests/test_context_guardian.py`.
- **Line endings:** `.gitattributes` enforces LF for `*.py` and `*.sh`, and CRLF for `*.ps1`.
- **Real demo output:** If your change affects `cg_doctor.py` or `read_symbol.py` output shown in `assets/demo.svg`, regenerate the image with `python assets/render_demo.py` instead of editing the SVG by hand.
- **Safe defaults:** Installers and hooks must not touch `.gitignore`, shell profiles, or global Git config. The guard hook (`scripts/cg_guard_hook.py`) must stay opt-in and fail open on malformed input.

## Running checks

Run the full test suite from the repository root before opening a pull request:

```bash
python -m unittest discover -s tests -v
```

CI runs this suite on Ubuntu, macOS, and Windows with Python 3.10 and 3.12 (`.github/workflows/tests.yml`).

To test installer targets without touching disk:

```bash
bash install.sh --all-agents --dry-run
```

```powershell
.\install.ps1 -AllAgents -DryRun
```

## Pull request expectations

Keep each PR focused on one change. In the PR description, state:

1. **What changed and why.**
2. **Behavior before and after** (especially for parser, trimmer, or hook changes).
3. **Exact verification performed** (commands run, OS, Python version).
4. **Authorship category** (pick one):
   - **Human-authored:** A human wrote the substantive changes.
   - **Hybrid:** A human and one or more coding agents both made substantive changes.
   - **Autonomous agent-authored:** An agent made most substantive changes, with a human scoping and reviewing the diff.

If an agent contributed, note which tool or model was used and what the human verified directly. The submitting human is responsible for reviewing every changed line before submitting.
