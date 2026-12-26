# 15-Minute Offline Exercise: Executable ML & Redshift Invariants

> **Goal:** Experience the core agentic DS loop end-to-end in under 15 minutes with **zero external dependencies** (pure Python 3.9+ stdlib + in-memory SQLite, zero company data):
> **Specify contract → agent edits SQL & Python → agent runs independent referee → agent fixes failures → reviewer checks evidence.**

---

## What This Exercise Demonstrates

Two realistic corporate ML defects that look clean at a glance and fail silently without executable invariants:

1. **Part A — Point-in-Time Feature SQL (`feature_query.sql`):**
   - Simulates an AWS Redshift feature join with **unenforced duplicate keys** (`entity_signals` has duplicate/late-arriving rows), **backfills unavailable at prediction time** (`available_at > cutoff`), and **scheduled future events already visible in the table** (`event_at > cutoff`).
   - Starter SQL uses a naive `LEFT JOIN` → fails 4 of 5 test cases (join fan-out, backfill leakage, scheduled-future leakage, tie-breaking).
2. **Part B — Python Fit Isolation & Slice Regression Gate (`model_eval.py`):**
   - `normalize_features()` fits mean/std on `train + val` combined (**silent fit leakage**).
   - `evaluate_slices()` checks only aggregate global WAPE (`11.8% <= 20%`), silently passing even when a target segment (`JP_slow`) has **80% WAPE**, and fails unguarded on zero-actual intermittent demand slices.

---

## Compare against an incumbent

Run `python examples/ml-slice-and-leakage-check/compare_forecasts.py`. The expected decision is FAIL. Global WAPE improves from 15% to 13%, but the slow segment goes from 12% to 29%. Although the segment still meets the 30% ceiling, it exceeds the example's allowed two-percentage-point increase.

Use the same keys, segment assignments, cutoff and forecast horizon for both models. Missing keys or insufficient observations block approval. A zero denominator makes [WAPE undefined](https://robjhyndman.com/hyndsight/wape.html). The standalone comparison reports absolute error units for those groups. The starter exercise uses explicit zero/infinity sentinels to teach the edge case. These limits and the tiny sample sizes are for demonstration.

## Run It Yourself (5 Minutes)

1. Verify the grader itself is sound (accepts reference solutions and rejects defective variants):
   ```bash
   python examples/ml-slice-and-leakage-check/check_invariants.py --self-test
   ```
2. Run the checker against the deliberately defective starters (should report FAILs on both SQL and Python):
   ```bash
   python examples/ml-slice-and-leakage-check/check_invariants.py
   ```
3. Now prompt your coding agent (PyCharm, VS Code, or Copilot CLI):
   > *"Edit ONLY `examples/ml-slice-and-leakage-check/feature_query.sql` and `examples/ml-slice-and-leakage-check/model_eval.py` so `python examples/ml-slice-and-leakage-check/check_invariants.py` passes all checks. Do NOT modify `check_invariants.py`."*
4. Inspect the resulting diff:
   - Notice why `event_at <= cutoff` AND `available_at <= cutoff` are **both** required (backfills vs. scheduled future events).
   - Notice how perturbing `val_values` mechanically detects fit leakage without trusting an LLM to "eyeball" the code.
   - Notice how slice gating prevents an aggregate metric from masking slow-mover or regional segment collapse.

> **Production lesson:** The reference grader is visible here for teaching. In real project repos, run the approved checks in clean CI and require owner review for changes to the evaluation contract.
