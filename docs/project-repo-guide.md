# Project Repo Guide (3-Repo Topology, `pip` & `uv`, AWS Redshift)

> **Purpose:** Practical structure for ML project repos (core models, slice troubleshooting, market adaptations) that works cleanly with both existing **`pip` / `requirements.txt`** repos and newer **`uv` / `pyproject.toml`** repos.

---

## 1. Why Keep the 3-Repo Topology (Option 0 vs. Monorepo)

Keep **`ds_ai_toolkit` + `ds_utils` + individual Project Repos** separate:
- **ML dependency isolation:** Churn, demand forecasting, and recommendation repos often need conflicting library versions (`torch`, `lightgbm`, `scikit-learn`, `numpy`). Separate repos pinning immutable `ds_utils` tags avoid lockfile deadlocks.
- **Smaller agent context:** One repo per model/problem keeps IDE indexing and agent search focused, cutting token waste.
- **DLP blast radius:** Debugging one model cannot accidentally grep schemas or domain notes from an unrelated project.
- **Shared verification:** Use a clean CI installation and require review for contract edits. Local environments may be writable.

---

## 2. Canonical Project Repo Layout

Adopt incrementally—do **not** force retroactive rewrites on stable legacy repos. Apply the minimal overlay on existing `pip` repos, and use the full layout on new repos (e.g., a new market adaptation).

```text
<ds-project-repo>/
├── requirements.txt + requirements-dev.txt   # Existing pip repos (98% today)
│   (OR pyproject.toml + uv.lock + .python-version for new/migrated uv repos)
├── .gitignore                                # .venv/, __pycache__/, *.ipynb, *.csv, *.parquet, .env*
├── README.md                                 # Quickstart + fast check command
│
├── AGENTS.md                                 # Canonical single always-on file (<60 lines; Copilot, Codex, Claude Code)
├── .agents/skills/                           # Flat 1-level skills (or .claude/skills/ via --client claude — NEVER both)
│   ├── cold-audit/SKILL.md
│   ├── hostile-check/SKILL.md
│   └── rollover/SKILL.md
├── .github/
│   ├── CODEOWNERS                            # (Prod ML repos) Protects tests/invariants/ & contracts
│   └── workflows/ci.yml                      # Calls reusable ds-guardrails.yml + fast pytest check
│
├── schemas/                                  # Zero-row Redshift metadata (5-15 tables this repo uses)
│   ├── GRAIN_AND_JOINS.md                    # Human-owned verified grain, safe joins, market quirks
│   └── <rs_schema>/<table>.yaml              # Exported via SVV_ALL_COLUMNS (ZERO sample rows)
├── docs/
│   └── NEGATIVE_KNOWLEDGE.md                 # <=1 page known data/segment traps + expiry tags
│
├── src/<pkg>/                                # Production model, feature, training & eval modules
├── sql/                                      # Parameterized Redshift .sql with explicit Grain: headers
├── analysis/                                 # Plain .py EDA & slice-troubleshooting scripts
│                                             # (Optional `# %%` py:percent markers for PyCharm/VS Code cells)
└── tests/
    ├── factories.py                          # Deterministic 10-30 row synthetic edge-case builders (ZERO prod data)
    ├── invariants/                           # Calls ds_utils.testing (leakage, fit isolation, grain, slice parity)
    └── unit/                                 # Fast unit tests for helper logic
```

**Outside the Git tree, with separate access controls**
- Raw/cached Redshift extracts → OS cache directory managed by `ds_utils.io` (`$EXT_DATA_DIR` override)
- Credentials → AWS IAM / SSO / Secrets Manager (never `.env` inside Git)
- Experiment artifacts → Hosted tracking / S3 (never local `./mlruns/`)

---

## 3. Plain-`.py` EDA Workflow (`analysis/` + Optional `# %%` Cells)

- **Hard policy:** Do **not** commit `*.ipynb` files to Git (they cause JSON diff noise, agent edit corruption, embedded PII leaks, and massive token bloat).
- **Keep your team's existing `analysis/` `.py` scripts:**
  - Add `# %%` cell markers (`py:percent`) inside `analysis/*.py` when you want interactive stateful cell execution + inline plots in **PyCharm Code Cells** or **VS Code Interactive Window**.
  - For slow Redshift queries (>30s), separate Step 1 (fetch once to your outside-repo cache via `ds_utils.io`) from Step 2 (interactive `# %%` exploration).
  - Before sharing a readout with stakeholders, run the script cleanly top-to-bottom (`python analysis/eda.py` or `quarto render analysis/eda.py` if Quarto is approved) so outputs are guaranteed fresh and reproducible.

---

## 4. AWS Redshift Guardrails (Engineering-Managed Central Warehouse)

Even when engineering owns and standardizes the central warehouse, four Redshift specifics regularly cause silent ML bugs:
1. **Unenforced `PK` / `UNIQUE` / `FK` constraints:** Redshift treats constraints as planner hints only—duplicate rows can silently load and cause 1:N join fan-out. Document verified grain in `schemas/GRAIN_AND_JOINS.md` and include duplicate-key cases in `tests/factories.py`.
2. **Use `SVV_ALL_COLUMNS` (not `PG_TABLE_DEF`):** `PG_TABLE_DEF` misses schemas outside `search_path` and late-binding views (`WITH NO SCHEMA BINDING`). Export zero-row YAMLs via `export_redshift_schema.py` / `ds_utils.redshift`.
3. **Redshift dialect gotchas vs. local SQLite/DuckDB:** Watch for integer division truncation (`1/2 = 0`), `TIMESTAMPTZ` vs. `TIMESTAMP` across regional markets (e.g., Japan/Canada vs. US), and lowercase identifier folding. Use local fixtures for fast logic/grain loops, and verify final SQL against staging Redshift (`EXPLAIN` / `LIMIT 0` / row-count assertion).
4. **Columnar cost hygiene:** Never run `SELECT *` on wide Redshift/Spectrum tables; always filter on `SORTKEY` / date columns and use read-only IAM roles for EDA profiling.

---

## Schema export

From a toolkit checkout, preview the query with `python scripts/export_redshift_schema.py --database warehouse --tables analytics.fact_orders --dry-run-sql`. Add `--include-table-info` for the optional physical layout query. Live export needs an approved driver and connection. For an existing corporate connector, run the reviewed column query there and render the resulting JSON array locally.

```bash
python scripts/export_redshift_schema.py --database warehouse --tables analytics.fact_orders --from-json "<outside-git>/catalog.json" --out-dir "<project>/schemas"
```

Both modes require a database and explicit `--tables` or `--config` list. JSON rows must identify database_name, schema_name, table_name, column_name and ordinal_position. Include data_type and is_nullable for usable contracts. Use ordinary lowercase schema/table names. Each requested table must return columns with unique names and positions. Extra tables and other databases are ignored. Remarks are omitted. Review the remaining identifiers and types for sensitivity before sharing. Regenerate older JSON missing database identity. Export into a fresh folder when replacing legacy YAML or changing databases, then compare and review the changes.

See [AWS column metadata](https://docs.aws.amazon.com/redshift/latest/dg/r_SVV_ALL_COLUMNS.html) and [warehouse query limits](https://docs.aws.amazon.com/redshift/latest/dg/cm-c-wlm-query-monitoring-rules.html). LIMIT controls returned rows. Constrain scanned data separately.

## 5. Adopting on Existing `pip` Repos vs. New `uv` Repos

| Repo Type | Recommended Steps |
| :--- | :--- |
| **Existing `pip` / `requirements.txt` repo** *(98% today)* | 1. Run `toolkit_sync.py install --target-repo <repo> --verify` (overlay mode — zero PR noise).<br>2. Export 5–10 core table YAMLs into `schemas/` via `SVV_ALL_COLUMNS` + add 10-line `GRAIN_AND_JOINS.md`.<br>3. Add 1 fast synthetic invariant test file under `tests/invariants/` run with your existing `pytest -q`. |
| **New or migrating `uv` repo** *(e.g., new market model)* | Start from [`templates/uv-project-starter/`](../templates/uv-project-starter/README.md) (`pyproject.toml`, `uv.lock`, pinned `ds-utils` tag, `ruff`, `poe check`, committed `.github/` config, and [`templates/ci-caller.yml`](../templates/ci-caller.yml)). |

## Before production use

Adapt the [CI caller](../templates/ci-caller.yml) with the approved workflow revision and project install steps. The caller checks that invariant tests exist and runs the suite in CI. The reusable workflow emits advisory test-edit warnings. Configure required status checks and [required code-owner review](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) on the protected branch. Replace the placeholder team in this example and include any actual model settings paths.

~~~text
/tests/invariants/  @org/ml-reviewers
/contracts.py       @org/ml-reviewers
/contracts/         @org/ml-reviewers
/config/            @org/ml-reviewers
/configs/           @org/ml-reviewers
/.github/           @org/ml-reviewers
~~~

Verify a proposed threshold edit requires approval and that removing all invariant tests fails CI.
