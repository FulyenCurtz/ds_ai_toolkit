# Proposed additions to the existing ds_utils package

Start with one project fixture. Move checks into the shared package when another use confirms the interface. Keep the project owner responsible for domain definitions and acceptable error. The scripts and examples in this toolkit run independently of ds_utils.

## Acceptance contracts

| Check | Evidence and cases |
| --- | --- |
| Point-in-time correctness | Declare event time, availability time, timezone and cutoff inclusivity. For the inclusive exercise, perturb rows with `event_at > cutoff OR available_at > cutoff`. Features and keys at the cutoff must stay unchanged. Include exact equality, a backfill and a scheduled event. |
| Fit isolation | Fit the entire pipeline twice with the same training set and seed while perturbing validation values and labels. Verify every training output, length, key and fitted preprocessing state. Include scalers, encoders, imputers and feature selection. Validate transformed holdout values against a known example. |
| Grain and totals | Compare full expected key sets and duplicate counts before and after each join. Test history-free entities, one-to-many fan-out and equal row counts with a swapped key. Reconcile sums with documented tolerances. |
| Model regression | Align incumbent and candidate to an independently frozen population. Check exact prediction keys, cutoffs, horizon, labels, and protected slice membership. Evaluate global and slice floors or ceilings and a separate allowed change against the incumbent on each out-of-time window. Report sample sizes and denominators. Missing keys, empty input or insufficient support prevent approval. |
| Market adaptation | Compare null rates, categorical coverage, units, timezone and eligibility rules before scoring. Validate market-specific stockout censoring, holidays and delayed labels against approved examples. |

The [forecast comparison](../examples/ml-slice-and-leakage-check/compare_forecasts.py) demonstrates absolute and relative limits for nonnegative demand. Use forecast error in units for all-zero windows. For ranking, churn and other tasks select appropriate metrics and direction. Keep the evaluation population and thresholds under human review.

## Boundaries and release

- Build on the team's authentication and read-only Redshift connector. Follow the [catalog contract](project-repo-guide.md#schema-export). Keep extracts and caches outside Git. Enforce access with OS permissions, client isolation and warehouse roles. Verify the cache destination even when supplied by an environment variable.
- Start with the current pip setup. Pin a reviewed commit or immutable release in the project's existing dependency mechanism. Keep heavy dependencies optional. Add public type hints, py.typed and a small API summary when the interface stabilizes.
- A local virtual environment can be writable. Run tests from a clean CI checkout using reviewed dependencies, require the check to pass and [require owner review](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) for edits to tests, contracts, model settings and workflows. The toolkit's diff warnings are advisory.
