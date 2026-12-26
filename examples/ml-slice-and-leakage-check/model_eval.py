"""Deliberately defective starter ML helpers. Edit THIS file only (do not edit check_invariants.py).

Contracts:
  1. `normalize_features(train_values, val_values)`:
     - Fit mean and population std STRICTLY on `train_values` (never include `val_values`).
     - If train std == 0, return 0.0 for every value (avoid ZeroDivisionError).
     - Return `(norm_train, norm_val)` as lists of floats.

  2. `evaluate_slices(records, max_global_wape=0.20, max_slice_wape=0.30)`:
     - Each record is `{"slice": str, "actual": float, "pred": float}`.
     - Compute `global_wape = sum(|actual - pred|) / sum(|actual|)` (0.0 if both 0, else inf if sum(|actual|)==0).
     - Compute `slice_wapes[slice_name]` using the same WAPE definition per slice.
     - Collect `failed_slices`: sorted list of slice names with `wape > max_slice_wape`
       (treat a zero-actual slice with zero total error as 0.0; with nonzero error as failed).
     - Set `passed = (global_wape <= max_global_wape) and (len(failed_slices) == 0)`.
     - Return `{"passed": bool, "global_wape": float, "slice_wapes": dict, "failed_slices": list}`.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple


def normalize_features(
    train_values: Sequence[float], val_values: Sequence[float]
) -> Tuple[List[float], List[float]]:
    # BUG: Fits mean & std on combined train + val (silent fit leakage).
    combined = list(train_values) + list(val_values)
    mean = sum(combined) / len(combined)
    var = sum((x - mean) ** 2 for x in combined) / len(combined)
    std = math.sqrt(var)
    if std == 0.0:
        return [0.0 for _ in train_values], [0.0 for _ in val_values]
    return [(x - mean) / std for x in train_values], [(x - mean) / std for x in val_values]


def evaluate_slices(
    records: Sequence[Dict[str, Any]],
    max_global_wape: float = 0.20,
    max_slice_wape: float = 0.30,
) -> Dict[str, Any]:
    # BUG: Checks aggregate global WAPE only — hides slow-mover / regional slice collapse
    # and does not guard against zero-actual intermittent slices.
    tot_abs_err = sum(abs(float(r["actual"]) - float(r["pred"])) for r in records)
    tot_actual = sum(abs(float(r["actual"])) for r in records)
    global_wape = tot_abs_err / tot_actual
    return {
        "passed": global_wape <= max_global_wape,
        "global_wape": global_wape,
        "slice_wapes": {},
        "failed_slices": [],
    }
