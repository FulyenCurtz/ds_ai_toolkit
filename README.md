# DS AI Toolkit

A lightweight, corporate-ready toolkit for **high-ROI, low-ceremony AI-assisted Data Science & ML workflows** across **PyCharm, VS Code, and GitHub Copilot CLI** — designed for Python + SQL / AWS Redshift teams running core ML models, slice troubleshooting, and market adaptations under API credit budgets.

Licensed under **[`MIT-0` (MIT No Attribution)](LICENSE)** — zero third-party dependencies for toolkit scripts (Python 3.9+ stdlib only), works with both existing **`pip` / `requirements.txt`** repos and newer **`uv` / `pyproject.toml`** repos, and supports standard **`.py` `analysis/`** scripts (no `.ipynb` required).

---

## Why This Repo Exists (3-Repo Architecture)

This repo is **Layer 1** of a clean 3-repo Data Science stack:

1. **`ds_ai_toolkit` (this repo — Process, Skills & Guardrails):** Lean `<60`-line workspace instructions, flat Agent Skills (`.github/skills/<name>/SKILL.md`), read-only diff packaging, skill syncing, reusable CI guardrails, starter templates, and distilled research. Zero runtime ML or warehouse dependencies.
2. **`ds_utils` (Team Python Package — Read-Only Executable Referee):** Version-pinned shared utilities (`ds_utils.testing` leakage/grain/slice invariants, `ds_utils.io` outside-repo data paths, `ds_utils.redshift` zero-row schema export). See [docs/ds-utils-integration-spec.md](docs/ds-utils-integration-spec.md).
3. **Project Repos (Core ML / Troubleshooting / Market Adaptation):** Clean separation between `src/`, `sql/`, `schemas/` (zero-row Redshift metadata), `analysis/` (`.py` scripts with optional `# %%` cells), and `tests/invariants/`. See [docs/project-repo-guide.md](docs/project-repo-guide.md).

---

## The 3 Daily Habits (No Logs, No Scorecards)

1. **Ground the Agent Before Coding:** Install the lean `.github/copilot-instructions.md` (`<60` lines) + shared `NEGATIVE_KNOWLEDGE.md` and zero-row Redshift `schemas/` so the agent stops guessing column names or hitting known warehouse/segment traps.
2. **Make Verification Executable ("Fail Loudly"):** Define grain, temporal cutoff, null/coverage, and target-slice invariants up front, then let the agent run fast local synthetic checks and repair implementation errors before human review. Try the 15-minute offline walkthrough in [`examples/ml-slice-and-leakage-check/`](examples/ml-slice-and-leakage-check/README.md).
3. **Use a Fresh Second Opinion Only When Stakes Warrant It:**
   - **Low stakes** (ad-hoc query, minor cleanup): short thread, quick sanity check, ship. Skip all audit ceremony.
   - **Consequential PRs** (feature transform, model/slice change, market adaptation): pack a bounded diff + actual test status with `ds_context_pack.py` and run **`/cold-audit`** in a brand-new Ask-mode chat.
   - **Exec / ROI / causal / segment-diagnosis claims:** run **`/hostile-check`** in a brand-new Ask-mode chat to generate 1–3 cheap falsification checks, then run those checks yourself before presenting.

> Full 1-page team guide: [docs/daily-workflow.md](docs/daily-workflow.md)  
> Distilled empirical evidence & rationale: [research/README.md](research/README.md)

---

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `.github/copilot-instructions.md` | Single-source workspace instructions (`<60` lines, byte-stable, inline rationale comments; works across PyCharm, VS Code, Copilot CLI). |
| `.github/skills/<name>/SKILL.md` | 3 flat manual Agent Skills (`disable-model-invocation: true`): `/cold-audit`, `/hostile-check`, and `/rollover`. |
| `.github/workflows/ds-guardrails.yml` | Reusable GitHub Actions guardrail workflow (DLP/size/`*.ipynb` ban, `<60`-line & duplicate-instruction sentinel, flat-skills check, test-tamper watch). |
| `docs/daily-workflow.md` | 1-page team playbook: stakes gate, skill decision matrix, PyCharm/VS Code/CLI tips. |
| `docs/ds-utils-integration-spec.md` | Blueprint for Layer 2 (`ds_utils`): read-only `ds_utils.testing` referees (leakage, fit-isolation, grain, slice regression, market coverage), outside-repo `ds_utils.io`, `SVV_ALL_COLUMNS` exporter, and `py.typed` + `API_SUMMARY.md`. |
| `docs/project-repo-guide.md` | Project repo conventions for both `pip`/`requirements.txt` (existing repos) and `uv`/`pyproject.toml` (new repos), Redshift guardrails, and plain-`.py` `analysis/` workflows. |
| `examples/ml-slice-and-leakage-check/` | 15-minute offline synthetic exercise (pure Python stdlib + SQLite) demonstrating join fan-out, backfill leakage, scaler fit leakage, and aggregate-vs-slice regression hiding. |
| `scripts/toolkit_sync.py` | Stdlib Python CLI (`install`, `verify`, `uninstall`) supporting local overlay mode (`.git/info/exclude`) or tracked mode; checksum-safe against untracked collisions and local edits. |
| `scripts/ds_context_pack.py` | Zero-token, read-only diff packager with full-packet DLP warning/redaction, explicit `INCOMPLETE` detection, bidirectional test-tamper watch, and `--with-skill` / `--copy` 1-paste mode. |
| `scripts/export_redshift_schema.py` | Zero-row AWS Redshift schema exporter over `SVV_ALL_COLUMNS` (`--dry-run-sql` works with zero DB drivers; live mode writes PII-free `schemas/*.yaml`). |
| `templates/` | Starter `NEGATIVE_KNOWLEDGE.md`, `GRAIN_AND_JOINS.md`, reusable CI caller, and minimal `pip` + `uv` project starters. |
| `research/` | Distilled, teammate-ready research notes separating reported empirical results from team defaults/hypotheses. |
| `tests/` | Stdlib `unittest` regression suite verifying sync safety, DLP redaction, `INCOMPLETE` flagging, tamper watch, and schema exporter. |

---

## Quick Start (Existing `pip` Repo — Zero PR Pollution)

### 1. Try the 15-Minute Offline Exercise First
```bash
python examples/ml-slice-and-leakage-check/check_invariants.py
python examples/ml-slice-and-leakage-check/check_invariants.py --self-test
```
See [examples/ml-slice-and-leakage-check/README.md](examples/ml-slice-and-leakage-check/README.md) for the guided agent loop.

### 2. Install as a Local Overlay Into an Existing Project Repo
```bash
python scripts/toolkit_sync.py install --target-repo "<path-to-work-ds-repo>" --verify
```
- Uses `.git/info/exclude` (UTF-8 no-BOM) so company `.gitignore` and PR diffs stay untouched.
- Refuses tracked **and** unmanaged untracked path collisions (`exit 2`), preserves pre-existing `.github/skills/`, and tracks SHA-256 checksums so `uninstall` never deletes locally edited files.
- Fill the 4-line repo override stub at the bottom of `.github/copilot-instructions.md`.
- Once your team decides to standardize a repo permanently, pass `--mode tracked` (or commit `.github/` directly) and wire `.github/workflows/ci.yml` using [`templates/ci-caller.yml`](templates/ci-caller.yml).

### 3. Run a Cold Audit on a Consequential Change
Run your normal tests first (`pytest -q`), then package the diff:
```bash
python .ds-toolkit/ds_context_pack.py \
  --base main \
  --intent "Fix demand forecast under-prediction on slow-moving SKUs without degrading global WAPE" \
  --invariants "grain=1 row per sku_id + forecast_date; no post-cutoff stockout cols; slow-mover bias within +/-5%" \
  --eval-note "pytest: 18 passed, 0 failed; slow-mover WAPE 0.41 -> 0.29, global WAPE 0.14 -> 0.14" \
  --with-skill cold-audit --copy
```
Open a **brand-new chat** manually set to **Ask** mode (in PyCharm, toggle active-file auto-context **OFF**), paste (`Ctrl+V`), and review findings.

---

## Clean Corporate Intake (History-Free Import)

All scripts in this repo are pure Python 3.9+ stdlib and licensed `MIT-0`. To import cleanly into an internal corporate GitHub organization without external commit history:
```bash
git -C "<source-copy>" archive --format=zip --output ds-ai-toolkit-export.zip HEAD
```
Unzip into a fresh internal repo after your organization's standard security review.

> **Security & DLP Note:** `.gitignore`, `.git/info/exclude`, `.copilotignore` (unsupported), and PyCharm `.aiignore` (ignored by GitHub Copilot) are **not** security boundaries for coding agents. Keep raw data and credentials physically outside Git working trees (e.g., OS cache directory / S3 + AWS IAM/SSO) and enable GitHub Copilot Content Exclusions.
