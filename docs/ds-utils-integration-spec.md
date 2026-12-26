# Layer 2 Specification: Proposed Additions to `ds_utils`

> **Rollout rule:** Start with one project-local synthetic fixture. Graduate a check into your team's existing **`ds_utils`** package once a second project or use case confirms the interface. Keep the model owner responsible for domain definitions and acceptable error thresholds. All scripts and examples in `ds_ai_toolkit` run independently of `ds_utils`.

---

## 1. Acceptance Contracts (`ds_utils.testing` — Optional Dev Extra)

| Check | Evidence & Edge Cases |
| :--- | :--- |
| **Point-in-time correctness** (`assert_no_future_leakage`) | Declare event time, availability time, timezone, and cutoff inclusivity. For an inclusive contract, perturb rows with `event_at > cutoff OR available_at > cutoff`—features and keys at cutoff must stay bit-identical. Include exact cutoff equality, a late backfill, and a scheduled future event. |
| **Fit isolation** (`assert_fit_isolation`) | Fit the full pipeline twice with the same training set and random seed while perturbing validation values and labels. Verify every training output, length, key, and fitted preprocessing state (scalers, encoders, imputers, feature selection). Validate transformed holdout values against a known example. |
| **Grain & totals** (`assert_join_conserves_grain_and_sum`) | Compare full expected key sets and duplicate counts before and after each join (critical on AWS Redshift where `PK`/`UNIQUE`/`FK` are unenforced). Test zero-history entities, 1:N fan-out, and equal row counts with a swapped key; reconcile numeric sums within tolerance. |
| **Model & slice regression** (`assert_slice_regression_gate`) | Align incumbent and candidate to an independently frozen population (exact keys, cutoffs, horizon, labels, protected slice membership). Enforce global and slice ceilings **plus** a separate allowed deterioration vs. incumbent on each out-of-time window. Report sample sizes and denominators; missing keys, empty input, or insufficient support block approval. |
| **Market adaptation** (`assert_market_feature_coverage`) | Compare feature null rates, dtype consistency, categorical coverage, units, timezone, and eligibility rules between reference and target markets (e.g., US → Canada / Japan). Validate market-specific stockout censoring, holidays, and delayed labels against approved examples. |

The standalone [forecast comparison](../examples/ml-slice-and-leakage-check/compare_forecasts.py) demonstrates absolute and relative limits for nonnegative demand (reporting error in units for all-zero windows). For churn or recommendations, choose task-appropriate metrics and direction.

---

## 2. Outside-Repo I/O, Zero-Row Schema Export & Discoverability

- **Zero-config outside-repo cache (`ds_utils.io`):** Default local extract caches to an OS path outside Git (e.g., `%LOCALAPPDATA%\ds_cache\<project>` on Windows or `~/.cache/ds_data/<project>` on POSIX) with an optional `$EXT_DATA_DIR` override; verify the resolved destination stays outside any Git working tree even when supplied via env var. Build on existing AWS IAM / SSO / Secrets Manager auth (never `.env` inside Git).
- **Zero-row Redshift catalog export (`ds_utils.redshift.export_schema`):** Graduate [`scripts/export_redshift_schema.py`](../scripts/export_redshift_schema.py) over the team's existing read-only Redshift connector, following the [schema export contract](project-repo-guide.md#schema-export) (scoped to one database + explicit table allowlist, omitting free-text `remarks` and zero sample rows).
- **Agent-discoverable packaging (`py.typed` + `API_SUMMARY.md`):** Once public helpers stabilize, ship `py.typed`, public type annotations, and a `<60`-line `API_SUMMARY.md` exposed via `ds_utils.api_summary()` so coding agents can inspect exact helper signatures with one command instead of scanning `site-packages`.

---

## 3. Dependency Pinning (`pip` & `uv`) & True Tamper Resistance

Always pin an immutable **Git tag** (`@v1.4.0`) or **40-character commit SHA**—never a floating `@main` branch:

- **Existing `pip` / `requirements.txt` repos (~98% today):**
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
- **Enforcement boundary:** Local virtual environments can be writable. Treat **clean CI execution** (with reviewed dependencies + `pytest --collect-only` invariant check) and **[required code-owner review](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)** on tests, contracts, model settings, and workflows as the real tamper barrier—the toolkit's diff warnings are advisory review prompts.
