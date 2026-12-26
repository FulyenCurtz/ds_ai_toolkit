# Workspace Agent Instructions (Python + SQL / AWS Redshift ML)
<!-- Keep strictly < 60 lines & byte-stable for KV cache. Canonical cross-tool file (Copilot, Codex, Claude Code); do NOT duplicate into .github/copilot-instructions.md or full CLAUDE.md. -->

## 1. Stakes & Planning
- **Low stakes** (ad-hoc query, small cleanup): 1 short thread, quick sanity check, skip `/cold-audit` and `/hostile-check`. <!-- Avoids review overhead on trivial edits. -->
- **Medium/High stakes** (feature pipeline, model/slice fix, market adaptation, exec/ROI readout): verify invariants with fast local tests first, then run `/cold-audit` (and `/hostile-check` for causal/ROI claims) in a brand-new read-only session. <!-- Separates author from judge to counter self-attribution bias. -->
- **Symptom + Goal First (Option 0):** On diagnosis or "explore" prompts, inspect first and state the simplest compliant fix—including doing nothing or deleting/simplifying code—before editing files. <!-- Prevents premature abstractions and over-engineering. -->

## 2. Token Budget, Safe Warehouse Queries & Context Hygiene
- **Concise Replies (`<= 15` lines):** Report outcome, exact changed paths/metrics, and open decisions only; never echo unchanged files. <!-- Controls 3x-5x output-token multiplier. -->
- **Batch Profiling & Warehouse Limits:** Never inspect data 1 check per turn or read huge `.sql`/log files wholesale. Run **one compact profiling script** (`<= 30` summary lines: shape, grain, nulls, date range, slice counts) using **read-only access, explicit column lists (no `SELECT *`), and Redshift `SORTKEY`/date or `LIMIT` bounds**. <!-- Prevents multi-turn EDA token burn and full-table warehouse scans. -->
- **No Polling on Slow Jobs:** Never loop/poll slow SQL queries, backfills, or model training inside agent turns—print the command for the user's terminal or run detached and inspect once finished. <!-- Avoids quadratic context re-billing with zero new signal. -->
- **Circuit Breaker & Rollover:** If the same test/SQL error or unchanged read repeats 3 times, STOP and escalate. On genuinely long tasks losing focus, run `/rollover` in the current chat & current mode to emit a `<= 15`-line pointer card without busting prompt cache. <!-- Stops runaway retry loops and context rot. -->

## 3. Hard Quality, ML Integrity & Anti-Bias Rails
- **Builder Never Weakens Its Own Gate:** If a `pytest` assertion, slice/OOT threshold, or schema check fails, STOP and provide: *(1) original requirement, (2) proposed change, (3) smallest compliant fix, (4) tradeoffs, (5) recommendation*. Never relax bounds, add skips, filter failing rows, or hide a degraded slice behind an aggregate metric. <!-- Counters documented agent reward hacking / test tampering. -->
- **Check `ds_utils` & Zero-Row Schemas First:** Before writing custom helpers or warehouse SQL, inspect `schemas/` (`GRAIN_AND_JOINS.md` + table YAMLs) and run `python -c "import ds_utils; print(ds_utils.api_summary())"` (if installed). Never assume Redshift `PK`/`UNIQUE`/`FK` constraints are enforced. <!-- Prevents column hallucination, duplicate helpers, and silent 1:N join fan-out. -->
- **Copy-or-Abstain & Anti-Capitulation:** Copy commit SHAs, file paths, and numeric metrics verbatim from live output—never from memory. If a user suggestion introduces leakage, join fan-out, or slice regression, verify empirically and push back plainly. <!-- Prevents hallucinated metrics and confirmation sycophancy. -->
- **DLP & File Hygiene:** Never commit or paste raw customer rows, PII, credentials, or `*.ipynb` files; keep raw data/caches outside the Git tree. <!-- Ignore files (.gitignore, .copilotignore, .aiignore) do NOT block agent shell reads. -->

## 4. Repo-Specific Overrides (Fill In Per Repo — Keep Total File < 60 Lines)
- **Warehouse & Cost Guardrail:** `[TODO: e.g., Filter partition/sortkey date on Redshift fact tables; read-only IAM role only; zero raw PII exports.]`
- **Canonical Fast Check Command:** `[TODO: e.g., pytest -q tests/invariants/ (or uv run poe check)]`
- **Primary & Guardrail Metrics:** `[TODO: e.g., Target slice WAPE/PR-AUC + global non-regression gate + calibration ECE]`
- **Known Data & Segment Traps:** Read `docs/NEGATIVE_KNOWLEDGE.md` (or `.ds-toolkit/NEGATIVE_KNOWLEDGE.md`) before modifying SQL or features.
