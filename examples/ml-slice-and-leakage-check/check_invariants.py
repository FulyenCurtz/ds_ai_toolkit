#!/usr/bin/env python3
"""Offline executable invariant referee for the 15-minute ML + Redshift SQL exercise.

Pure Python 3.9+ standard library + in-memory SQLite (zero external deps, zero prod data).
  - Run with no args to grade `feature_query.sql` and `model_eval.py`.
  - Run with `--self-test` to verify the referee accepts reference solutions and rejects
    known-bad SQL/Python defects.
"""

from __future__ import annotations

import importlib.util
import math
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

HERE = Path(__file__).resolve().parent

SCHEMA_SQL = """
CREATE TABLE predictions(
    entity_id INTEGER,
    market TEXT,
    cutoff TEXT
);
CREATE TABLE entity_signals(
    signal_id INTEGER,
    entity_id INTEGER,
    event_at TEXT,
    available_at TEXT,
    signal_val REAL
);
"""

# Synthetic cases covering grain preservation, duplicate keys (Redshift unenforced PK),
# backfill unavailability, scheduled future events, and deterministic tie-breaking.
SQL_CASES = [
    (
        "Zero-history entity kept (LEFT JOIN)",
        [(1, "CA", "2026-01-02")],
        [],
        [(1, "CA", "2026-01-02", None)],
    ),
    (
        "Multiple cutoffs & future event excluded",
        [(1, "US", "2026-01-02"), (1, "US", "2026-01-05")],
        [
            (1, 1, "2026-01-01", "2026-01-01", 30.0),
            (2, 1, "2026-01-04", "2026-01-04", 20.0),
            (3, 1, "2026-01-07", "2026-01-07", 90.0),
        ],
        [(1, "US", "2026-01-02", 30.0), (1, "US", "2026-01-05", 20.0)],
    ),
    (
        "Backfill unavailable at prediction time (available_at > cutoff)",
        [(2, "JP", "2026-02-05")],
        [
            (4, 2, "2026-02-01", "2026-02-03", 15.0),
            (5, 2, "2026-02-04", "2026-02-08", 95.0),
        ],
        [(2, "JP", "2026-02-05", 15.0)],
    ),
    (
        "Scheduled future event already visible (event_at > cutoff)",
        [(6, "CA", "2026-04-01")],
        [(11, 6, "2026-04-05", "2026-03-25", 60.0)],
        [(6, "CA", "2026-04-01", None)],
    ),
    (
        "Redshift-style duplicate keys, boundary cutoff & tie-breaking",
        [(3, "JP", "2026-03-01"), (4, "US", "2026-03-01"), (5, "CA", "2026-03-01")],
        [
            (6, 3, "2026-03-01", "2026-03-01", 90.0),
            (7, 3, "2026-03-01", "2026-03-01", 40.0),
            (8, 4, "2026-02-25", "2026-03-01", 25.0),
            (9, 4, "2026-02-25", "2026-02-27", 45.0),
            (10, 5, "2026-03-02", "2026-03-02", 50.0),
        ],
        [
            (3, "JP", "2026-03-01", 40.0),
            (4, "US", "2026-03-01", 25.0),
            (5, "CA", "2026-03-01", None),
        ],
    ),
]


def check_sql(query: str, verbose: bool = True) -> List[str]:
    failures: List[str] = []
    for name, preds, signals, expected in SQL_CASES:
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SCHEMA_SQL)
            db.executemany("INSERT INTO predictions VALUES (?, ?, ?)", preds)
            db.executemany("INSERT INTO entity_signals VALUES (?, ?, ?, ?, ?)", signals)
            db.execute("PRAGMA query_only = ON")
            allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
            db.set_authorizer(lambda op, *_: sqlite3.SQLITE_OK if op in allowed else sqlite3.SQLITE_DENY)
            db.set_progress_handler(lambda: 1, 100000)
            try:
                cur = db.execute(query)
                cols = [c[0] for c in (cur.description or ())]
                rows = cur.fetchmany(len(expected) + 2)
                ok = cols == ["entity_id", "market", "cutoff", "signal_val"] and sorted(
                    rows, key=repr
                ) == sorted(expected, key=repr)
            except sqlite3.Error as exc:
                ok = False
                rows = [f"SQL error: {exc}"]
            if not ok:
                failures.append(f"SQL: {name}")
            if verbose:
                print(f"[{'PASS' if ok else 'FAIL'}] SQL — {name}")
                if not ok:
                    print(f"       expected={expected}")
                    print(f"       observed={rows}")
    return failures


def check_python_helpers(
    normalize_fn: Callable[[Sequence[float], Sequence[float]], Tuple[List[float], List[float]]],
    eval_fn: Callable[..., Dict[str, Any]],
    verbose: bool = True,
) -> List[str]:
    failures: List[str] = []

    def _record(name: str, ok: bool, detail: str = "") -> None:
        if not ok:
            failures.append(f"PY: {name}")
        if verbose:
            print(f"[{'PASS' if ok else 'FAIL'}] PY  — {name}")
            if not ok and detail:
                print(f"       {detail}")

    # 1. Fit isolation test (perturbing val_values must not change norm_train!)
    try:
        train = [10.0, 20.0, 30.0]
        norm_train_a, norm_val_a = normalize_fn(train, [15.0, 25.0])
        norm_train_b, norm_val_b = normalize_fn(train, [15.0, 999999.0])
        expected_std = math.sqrt(((10.0 - 20.0) ** 2 + 0.0 + (30.0 - 20.0) ** 2) / 3.0)
        expected_train = [(x - 20.0) / expected_std for x in train]
        def matches(values, expected):
            return len(values) == len(expected) and all(
                math.isclose(v, e, abs_tol=1e-9) for v, e in zip(values, expected)
            )

        isolated = matches(norm_train_a, norm_train_b)
        accurate = (
            matches(norm_train_a, expected_train)
            and matches(norm_val_a, [(x - 20.0) / expected_std for x in (15.0, 25.0)])
            and matches(norm_val_b, [(x - 20.0) / expected_std for x in (15.0, 999999.0)])
        )
        _record(
            "Fit isolation (train normalization invariant to val perturbation)",
            isolated and accurate,
            f"train_a={norm_train_a}, train_b={norm_train_b}",
        )
    except Exception as exc:
        _record("Fit isolation", False, f"raised {exc}")

    # 2. Constant train feature edge case (std == 0)
    try:
        nt, nv = normalize_fn([5.0, 5.0, 5.0], [5.0, 10.0])
        ok_const = nt == [0.0, 0.0, 0.0] and nv == [0.0, 0.0]
        _record("Zero-variance train feature handling", ok_const, f"got ({nt}, {nv})")
    except Exception as exc:
        _record("Zero-variance train feature handling", False, f"raised {exc}")

    # 3. Slice regression hiding test (global WAPE=11.8% passes, but JP_slow WAPE=80% MUST fail!)
    records_hidden_collapse = [
        {"slice": "US_fast", "actual": 100.0, "pred": 95.0},
        {"slice": "US_fast", "actual": 100.0, "pred": 105.0},
        {"slice": "JP_slow", "actual": 10.0, "pred": 2.0},
        {"slice": "JP_slow", "actual": 10.0, "pred": 18.0},
    ]
    try:
        res = eval_fn(records_hidden_collapse, max_global_wape=0.20, max_slice_wape=0.30)
        ok_slice = (
            res.get("passed") is False
            and abs(float(res.get("global_wape", -1)) - (26.0 / 220.0)) < 1e-6
            and "JP_slow" in (res.get("failed_slices") or [])
            and "US_fast" not in (res.get("failed_slices") or [])
            and abs(float((res.get("slice_wapes") or {}).get("JP_slow", -1)) - 0.80) < 1e-6
        )
        _record(
            "Slice regression gate catches JP_slow collapse despite strong global WAPE",
            ok_slice,
            f"got {res}",
        )
    except Exception as exc:
        _record("Slice regression gate", False, f"raised {exc}")

    # 4. Zero-actual intermittent slow-mover slice (must not crash with ZeroDivisionError)
    records_zero_actual = [
        {"slice": "CA_fast", "actual": 50.0, "pred": 48.0},
        {"slice": "CA_slow_zero", "actual": 0.0, "pred": 0.0},
    ]
    try:
        res0 = eval_fn(records_zero_actual, max_global_wape=0.20, max_slice_wape=0.30)
        ok_zero = (
            res0.get("passed") is True
            and (res0.get("failed_slices") or []) == []
            and abs(float((res0.get("slice_wapes") or {}).get("CA_slow_zero", -1)) - 0.0) < 1e-6
        )
        _record(
            "Zero-actual intermittent slice (0 actual, 0 pred -> clean PASS)",
            ok_zero,
            f"got {res0}",
        )
    except Exception as exc:
        _record("Zero-actual intermittent slice", False, f"raised {exc}")

    # 5. Zero-actual false-positive demand slice (0 actual, nonzero pred -> MUST fail)
    records_zero_fp = [
        {"slice": "CA_fast", "actual": 50.0, "pred": 49.0},
        {"slice": "CA_slow_fp", "actual": 0.0, "pred": 4.0},
    ]
    try:
        res_fp = eval_fn(records_zero_fp, max_global_wape=0.20, max_slice_wape=0.30)
        ok_fp = res_fp.get("passed") is False and "CA_slow_fp" in (res_fp.get("failed_slices") or [])
        _record(
            "Zero-actual false-positive slice (0 actual, >0 pred -> FAIL)",
            ok_fp,
            f"got {res_fp}",
        )
    except Exception as exc:
        _record("Zero-actual false-positive slice", False, f"raised {exc}")

    # Independent global ceiling, valid control, and insufficient evidence.
    for name, rows, passed, failed in [
        ("Global 25% violates 20% even though every slice meets 30%",
         [{"slice": "slow", "actual": 100, "pred": 75}], False, []),
        ("Good control", [{"slice": "slow", "actual": 100, "pred": 90}], True, []),
        ("Empty population", [], False, []),
        ("Missing protected slice", [{"slice": "fast", "actual": 100, "pred": 90}], False, []),
    ]:
        try:
            result = eval_fn(rows, required_slices=("slow",))
            observed = {row["slice"] for row in rows}
            sufficient = "slow" in observed
            ok = (result.get("passed") is passed
                  and result.get("failed_slices") == failed
                  and result.get("missing_slices") == ([] if sufficient else ["slow"])
                  and (sufficient or result.get("status") == "INSUFFICIENT_EVIDENCE"))
            if rows:
                expected = abs(rows[0]["actual"] - rows[0]["pred"]) / rows[0]["actual"]
                ok = ok and math.isclose(result["global_wape"], expected)
            else:
                ok = ok and result["global_wape"] is None
            _record(name, ok, f"got {result}")
        except Exception as exc:
            _record(name, False, f"raised {exc}")

    return failures


def _load_model_eval() -> Any:
    mod_path = HERE / "model_eval.py"
    spec = importlib.util.spec_from_file_location("model_eval_target", mod_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {mod_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def self_test() -> int:
    ref_sql = """
    SELECT
        p.entity_id,
        p.market,
        p.cutoff,
        (
            SELECT s.signal_val
            FROM entity_signals AS s
            WHERE s.entity_id = p.entity_id
              AND s.event_at <= p.cutoff
              AND s.available_at <= p.cutoff
            ORDER BY s.event_at DESC, s.available_at DESC, s.signal_id DESC
            LIMIT 1
        ) AS signal_val
    FROM predictions AS p
    """
    bad_sqls = [
        "SELECT p.entity_id, p.market, p.cutoff, s.signal_val FROM predictions p LEFT JOIN entity_signals s ON s.entity_id = p.entity_id",
        ref_sql.replace("AND s.available_at <= p.cutoff", ""),
        ref_sql.replace("AND s.event_at <= p.cutoff", ""),
        ref_sql.replace("s.signal_id DESC", "s.signal_id ASC"),
    ]
    if check_sql(ref_sql, verbose=False):
        raise RuntimeError("Self-test failed: reference SQL did not pass.")
    for idx, bq in enumerate(bad_sqls, 1):
        if not check_sql(bq, verbose=False):
            raise RuntimeError(f"Self-test failed: bad SQL #{idx} was not rejected.")

    def ref_normalize(
        train_values: Sequence[float], val_values: Sequence[float]
    ) -> Tuple[List[float], List[float]]:
        mean = sum(train_values) / len(train_values)
        var = sum((x - mean) ** 2 for x in train_values) / len(train_values)
        std = math.sqrt(var)
        if std == 0.0:
            return [0.0 for _ in train_values], [0.0 for _ in val_values]
        return [(x - mean) / std for x in train_values], [(x - mean) / std for x in val_values]

    def ref_eval(
        records: Sequence[Dict[str, Any]],
        max_global_wape: float = 0.20,
        max_slice_wape: float = 0.30,
        required_slices: Sequence[str] = (),
    ) -> Dict[str, Any]:
        def _wape(rows: Sequence[Dict[str, Any]]) -> float:
            err = sum(abs(float(r["actual"]) - float(r["pred"])) for r in rows)
            act = sum(abs(float(r["actual"])) for r in rows)
            if act == 0.0:
                return 0.0 if err == 0.0 else float("inf")
            return err / act

        by_slice: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in records:
            by_slice[str(r["slice"])].append(r)
        missing = sorted(set(required_slices) - set(by_slice))
        global_wape = _wape(records) if records else None
        slice_wapes = {k: _wape(v) for k, v in sorted(by_slice.items())}
        failed_slices = sorted(k for k, w in slice_wapes.items() if w > max_slice_wape)
        sufficient = global_wape is not None and not missing
        passed = sufficient and global_wape <= max_global_wape and not failed_slices
        return {
            "passed": passed,
            "missing_slices": missing,
            "status": ("PASS" if passed else "FAIL") if sufficient else "INSUFFICIENT_EVIDENCE",
            "global_wape": global_wape,
            "slice_wapes": slice_wapes,
            "failed_slices": failed_slices,
        }

    if check_python_helpers(ref_normalize, ref_eval, verbose=False):
        raise RuntimeError("Self-test failed: reference Python helpers did not pass.")

    def truncated(train, val):
        x, y = ref_normalize(train, val)
        return (x[:-1] if len(set(train)) > 1 else x), y

    def ignores_global(*args, **kwargs):
        result = ref_eval(*args, **kwargs)
        if result["status"] != "INSUFFICIENT_EVIDENCE":
            result["passed"] = not result["failed_slices"]
        return result

    for normalize, evaluate in [(truncated, ref_eval), (ref_normalize, ignores_global)]:
        if not check_python_helpers(normalize, evaluate, verbose=False):
            raise RuntimeError("Self-test failed to reject a defective Python implementation.")

    # Verify starter defective files DO fail
    starter_sql = (HERE / "feature_query.sql").read_text(encoding="utf-8-sig")
    if not check_sql(starter_sql, verbose=False):
        raise RuntimeError("Self-test failed: starter feature_query.sql should fail.")
    mod = _load_model_eval()
    if not check_python_helpers(mod.normalize_features, mod.evaluate_slices, verbose=False):
        raise RuntimeError("Self-test failed: starter model_eval.py should fail.")

    print("Self-test PASS: referee accepted reference SQL/Python and rejected all defective variants.")
    return 0


def main(argv: Sequence[str]) -> int:
    if argv == ["--self-test"]:
        return self_test()
    if argv:
        print("Usage: python check_invariants.py [--self-test]", file=sys.stderr)
        return 2

    query = (HERE / "feature_query.sql").read_text(encoding="utf-8-sig")
    mod = _load_model_eval()
    sql_fails = check_sql(query, verbose=True)
    py_fails = check_python_helpers(mod.normalize_features, mod.evaluate_slices, verbose=True)
    total = len(sql_fails) + len(py_fails)
    print(f"\nSummary: {total} invariant failure(s).")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
