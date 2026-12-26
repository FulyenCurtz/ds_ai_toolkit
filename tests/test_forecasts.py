"""Synthetic evaluation policy regressions."""

import runpy
import unittest
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/ml-slice-and-leakage-check"
compare = runpy.run_path(str(EXAMPLE / "compare_forecasts.py"))["compare"]


class ComparisonTests(unittest.TestCase):
    def evaluate(self, new, *, segment="slow", actual=100, min_count=1):
        return compare([("A", segment, actual), ("B", "fast", 900)],
                       [("B", 762), ("A", 88)], new, slice_limits={"slow": 0.30},
                       global_limit=0.20, max_increase=0.02, min_count=min_count,
                       zero_demand_max_units=0)

    def test_better_aggregate_but_worse_slice(self):
        result = self.evaluate([("A", 71), ("B", 799)])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["groups"]["global"]["status"], "PASS")
        self.assertAlmostEqual(result["groups"]["slow"]["candidate_wape"], 0.29)
        self.assertEqual(self.evaluate([("B", 799), ("A", 88)])["status"], "PASS")

    def test_coverage_and_validation(self):
        good = [("A", 88), ("B", 799)]
        for result in (self.evaluate(good, segment="fast"), self.evaluate(good, min_count=2),
                       self.evaluate([("A", 88), ("C", 799)]), self.evaluate(good[:1])):
            self.assertEqual(result["status"], "INSUFFICIENT_EVIDENCE")
        for bad in (good + good, [("A", float("nan")), ("B", 799)]):
            with self.assertRaises(ValueError):
                self.evaluate(bad)

    def test_zero_demand_uses_units(self):
        for units, expected in [(0, "PASS"), (1, "FAIL")]:
            result = self.evaluate([("A", units), ("B", 799)], actual=0)
            row = result["groups"]["slow"]
            self.assertIsNone(row["candidate_wape"])
            self.assertEqual(row["candidate_error_units"], units)
            self.assertEqual(result["status"], expected)
