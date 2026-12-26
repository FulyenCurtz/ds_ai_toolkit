"""Example policy for comparing two demand forecasts on one fixed evaluation window.

Use keys such as (entity, market, cutoff, horizon). Freeze segment membership
and actuals independently of either model. Run once per out-of-time window.
All limits are explicit business choices. WAPE limits and deltas are fractions.
"""

import math
from typing import Any, Dict, Hashable, Iterable, Mapping, Tuple


def _index(pairs):
    values = {}
    for key, prediction in pairs:
        if key in values:
            raise ValueError("Duplicate prediction key")
        values[key] = prediction
    return values


def compare(
    population: Iterable[Tuple[Hashable, str, float]],
    incumbent: Iterable[Tuple[Hashable, float]],
    candidate: Iterable[Tuple[Hashable, float]],
    *,
    slice_limits: Mapping[str, float],
    global_limit: float,
    max_increase: float,
    min_count: int,
    zero_demand_max_units: float,
) -> Dict[str, Any]:
    """Return evidence per group. Refuse duplicated keys and invalid policy settings."""
    if min_count < 1 or "global" in slice_limits or any(
        not math.isfinite(v) or v < 0
        for v in (global_limit, max_increase, zero_demand_max_units, *slice_limits.values())
    ):
        raise ValueError("Invalid limits or reserved slice name")
    expected = _index((key, (segment, actual)) for key, segment, actual in population)
    old, new = _index(incumbent), _index(candidate)
    if not expected or expected.keys() != old.keys() or expected.keys() != new.keys():
        return {"status": "INSUFFICIENT_EVIDENCE", "reason": "empty or mismatched keys"}

    groups = {"global": []}
    groups.update({name: [] for name in slice_limits})
    for key, (segment, actual) in expected.items():
        row = (actual, old[key], new[key])
        if any(not math.isfinite(x) or x < 0 for x in row):
            raise ValueError("Expected finite, nonnegative demand and forecasts")
        groups["global"].append(row)
        if segment in slice_limits:
            groups[segment].append(row)

    evidence = {}
    for name, rows in groups.items():
        total = sum(a for a, _, _ in rows)
        errors = [sum(abs(row[0] - row[i]) for row in rows) for i in (1, 2)]
        before, after = [err / total if total else None for err in errors]
        if len(rows) < min_count:
            status = "INSUFFICIENT_EVIDENCE"
        elif total == 0:
            status = "PASS" if errors[1] <= zero_demand_max_units else "FAIL"
        else:
            limit = slice_limits.get(name, global_limit)
            status = "PASS" if after <= min(limit, before + max_increase) else "FAIL"
        evidence[name] = dict(status=status, count=len(rows), actual_units=total,
                              incumbent_wape=before, candidate_wape=after,
                              incumbent_error_units=errors[0], candidate_error_units=errors[1])
    statuses = {row["status"] for row in evidence.values()}
    overall = next(s for s in ("FAIL", "INSUFFICIENT_EVIDENCE", "PASS") if s in statuses)
    return {"status": overall, "groups": evidence}


if __name__ == "__main__":
    import json

    result = compare(
        [("A", "slow", 100), ("B", "fast", 900)],
        [("A", 88), ("B", 762)], [("A", 71), ("B", 799)],
        slice_limits={"slow": 0.30}, global_limit=0.20, max_increase=0.02,
        min_count=1, zero_demand_max_units=0,
    )
    print(json.dumps(result, indent=2))
