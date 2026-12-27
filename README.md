# DS AI Toolkit

A lightweight, **vendor-agnostic** corporate toolkit for high-ROI, low-ceremony AI-assisted Data Science & ML workflows across **PyCharm and VS Code** using **GitHub Copilot, OpenAI Codex, or Anthropic Claude Code** — designed for Python + SQL / AWS Redshift teams running core ML models, slice troubleshooting, and market adaptations.

Licensed under **[`MIT-0` (MIT No Attribution)](LICENSE)** — zero third-party dependencies for toolkit scripts (Python 3.9+ stdlib only), works with both existing **`pip` / `requirements.txt`** repos and newer **`uv` / `pyproject.toml`** repos, and supports standard **`.py` `analysis/`** scripts (no `.ipynb` required).

---

## Why This Repo Exists (3-Repo, Vendor-Proof Architecture)

This repo is **Layer 1** of a clean 3-repo Data Science stack designed so **switching between Copilot, Codex, and Claude Code requires near-zero rework**:

1. **`ds_ai_toolkit` (this repo — Process, Skills & Guardrails):** Canonical `<60`-line root `AGENTS.md` (local conflict checks), flat open-standard Agent Skills (`.agents/skills/<name>/SKILL.md`), read-only diff packaging, conflict-safe skill syncing, reusable CI guardrails, starter templates, and distilled research. Zero runtime ML or warehouse dependencies.
2. **`ds_utils` (Team Python Package — Shared validation plan):** Proposed version-pinned shared utilities (`ds_utils.testing` leakage/grain/slice/market invariants, `ds_utils.io` outside-repo data paths, `ds_utils.redshift` zero-row schema export). See [docs/ds-utils-integration-spec.md](docs/ds-utils-integration-spec.md).
3. **Project Repos (Core ML / Troubleshooting / Market Adaptation):** Clean separation between `src/`, `sql/`, `schemas/` (zero-row Redshift metadata), `analysis/` (`.py` scripts with optional `# %%` cells), and `tests/invariants/`. See [docs/project-repo-guide.md](docs/project-repo-guide.md).

---

## The 3 Daily Habits (No Logs, No Scorecards)

1. **Ground the Agent Before Coding:** Install the lean root `AGENTS.md` (`<60` lines) + shared `NEGATIVE_KNOWLEDGE.md` and zero-row Redshift `schemas/` so any agent stops guessing column names or hitting known warehouse/segment traps.
2. **Make Verification Executable ("Fail Loudly"):** Define grain, temporal cutoff, null/coverage, and target-slice invariants up front, then let the agent run fast local synthetic checks and repair implementation errors before human review. Try the 15-minute offline walkthrough in [`examples/ml-slice-and-leakage-check/`](examples/ml-slice-and-leakage-check/README.md).
3. **Use a Fresh Second Opinion Only When Stakes Warrant It:**
   - **Low stakes** (ad-hoc query, minor cleanup): short thread, quick sanity check, ship. Skip all audit ceremony.
   - **Consequential PRs** (feature transform, model/slice change, market adaptation): pack a bounded diff + actual test status with `ds_context_pack.py` and run **`/cold-audit`** in a brand-new read-only session.
   - **Exec / ROI / causal / segment-diagnosis claims:** run **`/hostile-check`** in a brand-new read-only session to generate 1–3 cheap falsification checks, then run those checks yourself before presenting.

> Full 1-page team guide: [docs/daily-workflow.md](docs/daily-workflow.md)  
> Per-IDE & per-agent setup (PyCharm, VS Code × Copilot / Codex / Claude Code): [docs/client-notes.md](docs/client-notes.md)  
> Distilled empirical evidence & rationale: [research/README.md](research/README.md)

---

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `AGENTS.md` | Canonical single-source workspace instructions (`<60` lines, byte-stable, inline rationale comments; read natively by Copilot, Codex, and Claude Code v2.1.277+). |
| `.agents/skills/<name>/SKILL.md` | 3 flat open-standard Agent Skills (`disable-model-invocation: true`): `/cold-audit`, `/hostile-check`, and `/rollover`. |
| `.github/workflows/ds-guardrails.yml` | Reusable GitHub Actions guardrail workflow (DLP/size/`*.ipynb` ban, `<60`-line & cross-agent double-loading conflict sentinel, flat-skills & duplicate-skill guard, test-tamper watch). |
| `docs/daily-workflow.md` | 1-page team playbook: stakes gate, skill decision matrix, everyday ML walkthrough. |
| `docs/client-notes.md` | Cross-tool compatibility matrix and isolated PyCharm / VS Code / Copilot / Codex / Claude Code tips. |
| `docs/ds-utils-integration-spec.md` | Blueprint for Layer 2 (`ds_utils`): read-only `ds_utils.testing` referees, outside-repo `ds_utils.io`, `SVV_ALL_COLUMNS` exporter, `py.typed` + `API_SUMMARY.md`. |
| `docs/project-repo-guide.md` | Project repo conventions for both `pip`/`requirements.txt` (existing repos) and `uv`/`pyproject.toml` (new repos), Redshift guardrails, and plain-`.py` `analysis/` workflows. |
| `examples/ml-slice-and-leakage-check/` | 15-minute offline synthetic exercise (pure Python stdlib + SQLite) demonstrating join fan-out, backfill leakage, scaler fit leakage, and aggregate-vs-slice regression hiding. |
| `scripts/toolkit_sync.py` | Stdlib Python CLI (`install`, `bootstrap`, `verify`, `uninstall`) supporting overlay or tracked mode, `--client {auto,copilot,codex,claude,copilot-legacy}`, optional `--claude-bridge`, and local conflict checks. |
| `scripts/ds_context_pack.py` | Zero-token, read-only diff packager with full-packet DLP warning/redaction, explicit `INCOMPLETE` detection, bidirectional test-tamper watch, and `--with-skill` / `--copy` 1-paste mode (searches `.agents/`, `.claude/`, `.github/` skills). |
| `scripts/export_redshift_schema.py` | Zero-row AWS Redshift schema exporter over `SVV_ALL_COLUMNS` (`--dry-run-sql` works with zero DB drivers; see [schema export and migration](docs/project-repo-guide.md#schema-export) for required database and table filters). |
| `templates/` | Starter `NEGATIVE_KNOWLEDGE.md`, `GRAIN_AND_JOINS.md`, reusable CI caller, and minimal `pip` + `uv` project starters. |
| `research/` | Distilled, teammate-ready research notes separating reported empirical results from team defaults/hypotheses. |
| `tests/` | Stdlib `unittest` regression suite verifying sync safety, local conflict checks, DLP redaction, `INCOMPLETE` flagging, tamper watch, and schema exporter. |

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
# Default (PyCharm / VS Code Copilot, Copilot CLI, OpenAI Codex -> AGENTS.md + .agents/skills/)
python scripts/toolkit_sync.py install --target-repo "<path-to-work-ds-repo>" --verify

# If using Claude Code (installs skills into .claude/skills/; add --claude-bridge ONLY if Claude Code < 2.1.277)
python scripts/toolkit_sync.py install --target-repo "<path-to-work-ds-repo>" --client claude --verify
```
- Uses `.git/info/exclude` (UTF-8 no-BOM) so company `.gitignore` and PR diffs stay untouched.
- Refuses tracked collisions, unmanaged untracked collisions, AND double-loading conflicts (coexisting `.github/copilot-instructions.md` or duplicate skill directories) (`exit 2`), and tracks SHA-256 checksums so `uninstall` preserves locally edited files by default and leaves generated packets for manual review.
- Fill the 4-line repo override stub at the bottom of `AGENTS.md`.
- Once your team decides to standardize a repo permanently, pass `--mode tracked` and wire `.github/workflows/ci.yml` using [`templates/ci-caller.yml`](templates/ci-caller.yml).

### 3. Set up a fresh clone of an already standardized project

When the project already tracks AGENTS.md and the three skills, install just the ignored audit helper from an approved toolkit checkout.

```bash
python scripts/toolkit_sync.py bootstrap --target-repo "<path-to-work-ds-repo>"
```

Bootstrap preserves the tracked configuration. For older tracked Codex installations, add the three reviewed `agents/openai.yaml` policy files alongside the respective skills in the project first. The command verifies files. [Check actual client behavior](docs/client-notes.md) separately.

### 4. Run a Cold Audit on a Consequential Change
Run your normal tests first (`pytest -q`), then package the diff:
```bash
python .ds-toolkit/ds_context_pack.py \
  --base main \
  --intent "Fix demand forecast under-prediction on slow-moving SKUs without degrading global WAPE" \
  --invariants "grain=1 row per sku_id + forecast_date; no post-cutoff stockout cols; slow-mover bias within +/-5%" \
  --eval-note "pytest: 18 passed, 0 failed; slow-mover WAPE 0.41 -> 0.29, global WAPE 0.14 -> 0.14" \
  --with-skill cold-audit
```
Review the packet locally before sharing. Material omissions (including changes to `GRAIN_AND_JOINS.md`), missing intent, missing invariants or a missing evaluation note make the audit INCOMPLETE. Ordinary docs and lockfiles can be omitted. Compare against local changes and verify the test run on the same revision. A typed note is self-reported. Use a [fresh isolated session](docs/client-notes.md). See the [daily workflow](docs/daily-workflow.md) for optional `--context-lines N` and separate contract review.

---

## Clean Corporate Intake (History-Free Import)

All scripts in this repo are pure Python 3.9+ stdlib and licensed `MIT-0`. To import cleanly into an internal corporate GitHub organization without external commit history:
```bash
git -C "<source-copy>" archive --format=zip --output ds-ai-toolkit-export.zip HEAD
```
Unzip into a fresh internal repo after your organization's standard security review.

> **Security & DLP Note:** Ignore files (`.gitignore`, `.git/info/exclude`, `.copilotignore`, PyCharm `.aiignore`) are **not** security boundaries for coding agents. Keep raw data and credentials physically outside Git working trees (e.g., OS cache directory / S3 + AWS IAM/SSO) alongside your vendor's enterprise exclusion/permission controls.
