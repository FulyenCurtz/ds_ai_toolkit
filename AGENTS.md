# Workspace Agent Instructions (Python + SQL / AWS Redshift ML)
<!-- Keep strictly < 60 lines & byte-stable for KV cache. Canonical cross-tool file (Copilot, Codex, Claude Code); do NOT duplicate into .github/copilot-instructions.md or full CLAUDE.md. -->

## 1. Stakes & Planning
- **Low stakes** (ad-hoc query, small cleanup): 1 short thread, quick sanity check, skip `/cold-audit` and `/hostile-check`. <!-- Avoids review overhead on trivial edits. -->
- **Medium/High stakes** (feature pipeline, model/slice fix, market adaptation, exec/ROI readout): verify invariants with fast local tests first, then run `/cold-audit` (and `/hostile-check` for causal/ROI claims) in a brand-new read-only session. <!-- Separates author from judge to counter self-attribution bias. -->
- **Symptom + Goal First (Option 0):** On diagnosis or "explore" prompts, inspect first and state the simplest compliant fix—including doing nothing or deleting/simplifying code—before editing files. <!-- Prevents premature abstractions and over-engineering. -->

## 2. Token Budget, Safe Warehouse Queries & Context Hygiene
- **Concise Replies (`<= 15` lines):** Report outcome, exact changed paths/metrics, and open decisions only; never echo unchanged files. <!-- Controls 3x-5x output-token multiplier. -->
- **Profile Efficiently:** Batch related checks into one compact script (`<= 30` aggregate lines; zero raw rows). Use approved read-only access, explicit columns (no `SELECT *`), selective date/sortkey filters, and warehouse query limits (`LIMIT` alone does not bound Redshift scans). <!-- Prevents multi-turn EDA token burn and full-table scans. -->
- **No Polling on Slow Jobs:** Never loop/poll slow SQL queries, backfills, or model training inside agent turns—print the command for the user's terminal or run detached and inspect once finished. <!-- Avoids quadratic context re-billing with zero new signal. -->
- **Circuit Breaker & Rollover:** If the same test/SQL error or unchanged read repeats 3 times, STOP and escalate. On genuinely long tasks losing focus, run `/rollover` in the current chat & current mode to emit a `<= 15`-line pointer card without busting prompt cache. <!-- Stops runaway retry loops and context rot. -->

## 3. Hard Quality, ML Integrity & Anti-Bias Rails
- **Repair Implementation; Never Weaken Gates:** Keep acceptance criteria fixed while fixing code. Pause for human review (stating original requirement, failing case, smallest compliant fix, and tradeoffs) before changing assertions, skips, metric definitions, evaluation populations, thresholds, or access. <!-- Counters documented agent reward hacking / test tampering. -->
- **Ground SQL, Slices & `ds_utils` First:** Inspect `schemas/` (`GRAIN_AND_JOINS.md` + zero-row YAMLs) and run `python -c "import ds_utils; print(ds_utils.api_summary())"` (if installed) before coding. Check point-in-time availability, exact keys (Redshift keys are unenforced), and protected slices vs. incumbent on identical OOT windows; missing evidence blocks approval. <!-- Prevents column hallucination, fan-out, and hidden slice regressions. -->
- **Copy-or-Abstain & Anti-Capitulation:** Copy commit SHAs, file paths, and numeric metrics verbatim from live output—never from memory. If a user suggestion introduces leakage, join fan-out, or slice regression, verify empirically and push back plainly. <!-- Prevents hallucinated metrics and confirmation sycophancy. -->
- **DLP & File Hygiene:** Never commit or paste raw customer rows, PII, credentials, or `*.ipynb` files; keep raw data/caches outside the Git tree. <!-- Ignore files (.gitignore, .copilotignore, .aiignore) do NOT block agent shell reads. -->

## 4. Repo-Specific Overrides (Fill In Per Repo — Keep Total File < 60 Lines)
- **Warehouse & Cost Guardrail:** `[TODO: e.g., Filter partition/sortkey date on Redshift fact tables; read-only IAM role only; zero raw PII exports.]`
- **Canonical Fast Check Command:** `[TODO: e.g., pytest -q tests/invariants/ (or uv run poe check)]`
- **Primary & Guardrail Metrics:** `[TODO: e.g., Target slice WAPE/PR-AUC + incumbent delta + global non-regression gate]`
- **Known Data & Segment Traps:** Read `docs/NEGATIVE_KNOWLEDGE.md` (or `.ds-toolkit/NEGATIVE_KNOWLEDGE.md`) before modifying SQL or features.
