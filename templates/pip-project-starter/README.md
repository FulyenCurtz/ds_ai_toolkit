# Existing `pip` / `requirements.txt` Repo Onboarding (Zero-Rewrite Path)

Use this path for existing ML repos that already use `pip` and `requirements.txt`—**no migration to `uv` required**.

## 3 Quick Steps (<15 Minutes)
1. **Install the AI toolkit overlay** (hides kit files via `.git/info/exclude`, zero PR noise):
   ```bash
   python <path-to-ds_ai_toolkit>/scripts/toolkit_sync.py install --target-repo . --verify
   ```
   Fill the 4-line Repo-Specific Overrides block at the bottom of `.github/copilot-instructions.md`.
2. **Add zero-row Redshift schema context** for the 5–15 tables your model touches:
   - Export zero-row column YAMLs into `schemas/<schema>/<table>.yaml` via `scripts/export_redshift_schema.py` (or `ds_utils.redshift.export_schema`).
   - Copy `templates/GRAIN_AND_JOINS.md` into `schemas/GRAIN_AND_JOINS.md` and document verified grain & safe joins.
3. **Add one fast (`<10s`) synthetic invariant test** under `tests/invariants/` (calling `ds_utils.testing` once available):
   - Keep `pytest -q --tb=short tests/` as your `Canonical Fast Check Command` in `.github/copilot-instructions.md`.
   - Keep EDA/troubleshooting scripts as plain `.py` files under `analysis/` (optionally using `# %%` cell markers in PyCharm or VS Code).
