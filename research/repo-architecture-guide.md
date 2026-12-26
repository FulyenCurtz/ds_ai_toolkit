# 3-Repo Architecture, AWS Redshift Context & Option-0 Rejection Ledger

> **Scope:** Summarizes why our team keeps a 3-repo split (`ds_ai_toolkit` + `ds_utils` + individual ML project repos), how we supply safe AWS Redshift metadata, and which popular external patterns we deliberately reject.

---

## 1. Why the 3-Repo Split Beats a Monorepo (Option 0)

1. **ML Dependency Isolation:** Core models (churn, demand forecasting, customer recommendations) frequently diverge on `torch`, `lightgbm`, `scikit-learn`, and `numpy` versions. A shared monorepo lockfile (`uv workspaces` or monolithic `requirements.txt`) creates upgrade deadlocks; independent project repos pinning immutable `ds_utils` Git tags/SHAs avoid them.
2. **Scoped Agent Context:** Keeping one project per repo limits IDE indexing and agent search to one domain, reducing discovery loops and token burn.
3. **DLP Blast Radius:** An agent debugging Model A cannot accidentally grep table schemas or domain notes from Model B.
4. **Tamper-Resistant Verification Seam:** Installing `ds_utils` read-only in `.venv` prevents project coding agents from editing shared leakage/grain/slice assertion engines.

---

## 2. Schema, Grain & AWS Redshift Context Engineering

- **Reported empirical results:**
  - **Spider 2.0 (`arXiv:2411.07763`):** Frontier Text-to-SQL accuracy drops sharply (`~10–21%`) on enterprise warehouses with 1,000+ columns and missing foreign keys.
  - **Structured semantic & schema grounding (`arXiv:2311.07509`, `arXiv:2405.11706`, dbt 2026 benchmark):** Supplying explicit column/grain/join semantics lifts SQL accuracy dramatically without exposing raw warehouse rows.
  - **AWS Redshift Constraints Documentation:** Redshift strictly enforces `NOT NULL`, whereas `PRIMARY KEY`, `UNIQUE`, and `FOREIGN KEY` declarations are **unenforced planner hints**.
- **Team architecture decisions:**
  - Export **zero-row** YAML schemas via `SVV_ALL_COLUMNS` (`scripts/export_redshift_schema.py` → `ds_utils.redshift.export_schema`) strictly for the **5–15 tables** each project uses (covers native tables, views, and Glue/Spectrum external tables without `PG_TABLE_DEF` blind spots).
  - Pair exported YAMLs with a human-owned `schemas/GRAIN_AND_JOINS.md` specifying verified grain, safe joins, and market/timezone conventions.
  - Run local synthetic fixtures for fast logic/grain checks, and verify Redshift-specific SQL semantics (`1/2 = 0` integer division, `TIMESTAMPTZ`, late-binding views) against staging Redshift (`EXPLAIN` / `LIMIT 0` / row-count checks) before promotion.

---

## 3. Corporate DLP & Security Reality Check

- **Official documentation & advisories:**
  - `.gitignore` and `.git/info/exclude` hide files from Git only—not from terminal tools or IDE workspace agents.
  - **`.copilotignore` is unsupported** by GitHub Copilot, and **GitHub Copilot ignores JetBrains PyCharm `.aiignore`**.
  - Copilot Content Exclusions are an important enterprise layer, but should not be treated as a filesystem sandbox against prompt-injected tool execution (cf. `CVE-2025-53773`, `CVE-2025-59145`).
- **Team architecture decisions:**
  - **Physical isolation first:** Keep raw datasets and query caches outside the Git working tree (auto-default OS cache directory in `ds_utils.io`, `$EXT_DATA_DIR` override) and use AWS IAM / SSO / Secrets Manager instead of `.env` files.
  - **Layered defense:** Combine physical data separation + GitHub Copilot Content Exclusions + CI guardrails (`*.csv`/`*.parquet`/`*.pkl`/`*.ipynb`/`.env*`/file-size bans) + regex DLP checks as a warning layer.

---

## 4. Option-0 Rejection Ledger (Patterns Intentionally Omitted)

| Popular External Pattern | Why We Reject It Here |
| :--- | :--- |
| **DS + Utils Monorepo / `uv workspaces`** | Breaks on divergent ML/GPU deps; enlarges agent search surface and DLP blast radius. |
| **Live Prod Redshift MCP (`run_query`)** | Corporate DLP & indirect prompt-injection risk from free-text customer rows; zero-row `SVV_ALL_COLUMNS` YAMLs + `GRAIN_AND_JOINS.md` cover coding-time context safely. |
| **Self-Hosted Multi-Vendor LLM Proxies / Per-Turn Auto-Routers** | Ops + security burden (`CVE-2026-42208`); cache-blind per-turn switching increases cost `2.1x–2.4x` via cold prefills. Stick to sanctioned corporate Copilot rails. |
| **Heavyweight Scaffolding (Cookiecutter DS v2, Kedro, Great Expectations in `pytest`)** | Boilerplate folders and heavy config files confuse coding agents, slow inner `<2s` test loops, and get abandoned. |
| **Git Submodules / Duplicate Skill Directories** | Break PyCharm/IDE indexing, cause teammate checkout errors, and register duplicate slash commands in Copilot; use one flat synced skill folder (`.agents/skills/` or `.claude/skills/`) instead. |
| **Local DVC (`.dvc/cache`) & Local `./mlruns/`** | Multi-GB disk duplication and workspace indexing noise; use S3 URI manifests + hosted tracking when needed. |
