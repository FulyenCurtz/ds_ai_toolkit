# Layer 2 Specification: `ds_utils` Integration Blueprint

> **Purpose:** Define the high-ROI verification, DLP I/O, Redshift schema, and discoverability upgrades to add to your team's existing **`ds_utils`** package (Layer 2 of the 3-repo stack).  
> **Why `ds_utils` instead of `ds_ai_toolkit`?** Installing `ds_utils` as a pinned, read-only dependency inside `.venv` lets `ds_utils.testing` act as a **tamper-resistant executable referee** that coding agents inside project repos cannot silently edit to force green tests—while riding on the package teammates already import.

---

## 1. Read-Only Executable Referees (`ds_utils.testing`)

Installable as an optional dev extra (`pip install -e ...[testing]` or `ds-utils[testing]`). Keep every helper deterministic, fast (`<2s` on 10–30 row synthetic DataFrames), and zero-prod-data.

| Helper | Silent DS Failure Caught | Core Mechanism |
| :--- | :--- | :--- |
| **`assert_no_future_leakage(transform_fn, df, ts_col, cutoff)`** | Point-in-time & backfill leakage | Mutates all rows with `ts >= cutoff` (or `available_at > cutoff`) to extreme values and asserts transformed features at `cutoff` are bit-identical (`assert_frame_equal`). |
| **`assert_fit_isolation(pipeline, X_train, X_val)`** | Scaler/imputer/encoder fit leakage | Fits and transforms twice—once with original `X_val`, once with wildly perturbed `X_val`—and asserts `transform(X_train)` is invariant. |
| **`assert_join_conserves_grain_and_sum(before_df, after_df, key_cols, sum_cols)`** | Silent 1:N join fan-out (critical on Redshift's unenforced keys) | Verifies row count equals expected entity grain, key columns are unique, and numeric totals in `sum_cols` match within tolerance. |
| **`assert_slice_regression_gate(df, slice_col, actual_col, pred_col, metric_fn, global_max, slice_max)`** | Aggregate metric hiding segment collapse (e.g., slow-moving SKUs, Japan segment) | Evaluates **both** global guardrail metric and every priority slice (handling zero-denominator / intermittent demand cleanly); fails if any protected slice degrades beyond threshold. |
| **`assert_market_feature_coverage(ref_df, target_df, feature_cols, max_null_delta, check_categories)`** | Silent market-adaptation breaks (e.g., adapting US model to Canada) | Compares feature null rates, dtype consistency, and unseen/missing categorical codes between reference market and target market; catches features populated in one region but missing or encoded differently in another. |

---

## 2. Zero-Config Outside-Repo DLP I/O (`ds_utils.io` & `ds_utils.auth`)

Physical data separation beats `.gitignore` and regex scanners:
- **Zero-config default outside Git:** Resolve local data/extract caches automatically to an OS directory **outside** any Git working tree (e.g., `%LOCALAPPDATA%\ds_cache\<project>` on Windows or `~/.cache/ds_data/<project>` on POSIX), allowing `$EXT_DATA_DIR` as an optional override. *(Never fail just because an env var wasn't manually exported—friction causes teammates to fall back to `pd.read_parquet("./data/...")`.)*
- **Fail closed inside Git working trees:** Raise a clear error if a caller attempts to write or cache raw datasets inside a directory containing `.git`.
- **IAM/SSO-first auth:** Pull Redshift & S3 access via AWS IAM / SSO / Secrets Manager rather than `.env` files inside project repos.
- **Git-safe provenance helper:** `write_dataset_manifest(s3_uri, schema_hash, row_count, out_path)` writes tiny zero-row YAML provenance (`manifests/dataset_manifest.yaml`) instead of committing raw files or maintaining local DVC caches.

---

## 3. Zero-Row AWS Redshift Schema Exporter (`ds_utils.redshift.export_schema`)

Graduate [`scripts/export_redshift_schema.py`](../scripts/export_redshift_schema.py) directly into `ds_utils.redshift`:
- Queries **`SVV_ALL_COLUMNS`** (covers native tables, views, and Glue/Spectrum external tables; avoids `PG_TABLE_DEF` `search_path` and late-binding-view blind spots) plus optional `SVV_TABLE_INFO` (`diststyle`, `sortkey1`) when granted.
- Takes an explicit allowlist of the **5–15 tables** a project touches (`schemas/tables.txt`).
- Outputs compact, deterministic, **strictly zero-row** YAML files to `schemas/<schema>/<table>.yaml`.

---

## 4. Agent-Discoverable Packaging (`py.typed` + `API_SUMMARY.md`)

Because `ds_utils` installs into `.venv` / `site-packages` (gitignored and excluded from IDE search), coding agents inside project repos cannot easily discover its helpers unless you expose a tiny contract:
1. Add an empty **`py.typed`** marker and type hints on public functions so IDE LSP / linters catch hallucinated arguments immediately.
2. Bundle a **`<60`-line `API_SUMMARY.md`** inside the package and expose **`ds_utils.api_summary() -> str`** so root `AGENTS.md` can point any coding agent (Copilot, Codex, or Claude Code) at one 0-discovery command:
   ```bash
   python -c "import ds_utils; print(ds_utils.api_summary())"
   ```
3. Split optional extras (`redshift`, `ml`, `testing`) so lightweight analysis repos don't pull heavy ML dependencies.

---

## 5. Consuming Pinned `ds_utils` Versions (`pip` AND `uv`)

Always pin an immutable **Git tag** (`@v1.4.0`) or **40-character commit SHA**—never a floating `@main` branch:

- **Existing `pip` / `requirements.txt` repos (~98% of repos today):**
  ```text
  # requirements.txt
  ds-utils[redshift,ml] @ git+https://github.com/<org>/ds-utils.git@v1.4.0

  # requirements-dev.txt
  ds-utils[testing] @ git+https://github.com/<org>/ds-utils.git@v1.4.0
  pytest>=8.0
  ruff>=0.9
  ```
- **New / migrated `uv` / `pyproject.toml` repos:**
  ```toml
  [project]
  dependencies = ["ds-utils[redshift,ml]"]

  [dependency-groups]
  dev = ["ds-utils[testing]", "pytest>=8.3", "ruff>=0.9", "poethepoet>=0.32"]

  [tool.uv.sources]
  ds-utils = { git = "https://github.com/<org>/ds-utils.git", tag = "v1.4.0" }
  ```
- **Operational tip:** Keep cutting a `ds_utils` patch tag fast (<1 minute via a standard release workflow) so teammates never feel tempted to copy-paste helpers into project repos.
