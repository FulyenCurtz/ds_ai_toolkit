"""Stdlib unit tests for scripts/export_redshift_schema.py."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPORTER = ROOT / "scripts" / "export_redshift_schema.py"


class RedshiftSchemaExporterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="ds_redshift_export_test_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_dry_run_sql_and_identifier_validation(self) -> None:
        res = subprocess.run(
            [
                sys.executable,
                str(EXPORTER),
                "--database", "warehouse",
                "--tables",
                "analytics.fact_orders",
                "analytics.snap_customer_features",
                "--dry-run-sql", "--include-table-info",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("FROM svv_all_columns", res.stdout)
        self.assertIn("WHERE database_name = 'warehouse'\n  AND (", res.stdout)
        self.assertNotIn("remarks", res.stdout)
        self.assertIn("WHERE \"database\" = 'warehouse'", res.stdout)
        self.assertIn("analytics", res.stdout)
        self.assertIn("fact_orders", res.stdout)

        # Reject SQL injection attempt in table identifier
        bad = subprocess.run(
            [sys.executable, str(EXPORTER), "--tables", "analytics.orders; DROP TABLE x", "--dry-run-sql"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(bad.returncode, 0)

    def test_from_json_writes_zero_row_yaml(self) -> None:
        sample_rows = [
            {
                "database_name": "warehouse",
                "schema_name": "analytics",
                "table_name": "fact_orders",
                "column_name": "order_id",
                "ordinal_position": 1,
                "data_type": "bigint",
                "is_nullable": "NO",
                "remarks": "Primary order identifier (unenforced in Redshift)",
            },
            {
                "database_name": "warehouse",
                "schema_name": "analytics",
                "table_name": "fact_orders",
                "column_name": "market_code",
                "ordinal_position": 2,
                "data_type": "character varying(8)",
                "is_nullable": "YES",
                "remarks": "",
            },
        ]
        sample_rows.extend([
            dict(sample_rows[0], database_name="other", column_name="hidden"),
            dict(sample_rows[0], table_name="unrequested"),
        ])
        in_json = self.tmpdir / "svv_rows.json"
        in_json.write_text(json.dumps(sample_rows), encoding="utf-8")
        out_dir = self.tmpdir / "schemas"

        res = subprocess.run(
            [
                sys.executable,
                str(EXPORTER),
                "--database", "warehouse", "--tables", "analytics.fact_orders",
                "--from-json",
                str(in_json),
                "--out-dir",
                str(out_dir),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        yaml_path = out_dir / "analytics" / "fact_orders.yaml"
        self.assertTrue(yaml_path.is_file())
        content = yaml_path.read_text(encoding="utf-8")
        self.assertIn("STRICTLY ZERO SAMPLE ROWS", content)
        self.assertIn('name: "order_id"', content)
        self.assertNotIn("remarks", content)
        self.assertNotIn("Primary order", content)
        self.assertNotIn("hidden", content)
        self.assertEqual(list(out_dir.rglob("*.yaml")), [yaml_path])
        self.assertIn("nullable: false", content)
        self.assertIn('name: "market_code"', content)
        self.assertIn("nullable: true", content)


    def test_bad_or_incomplete_export_writes_nothing(self):
        row = dict(database_name="db", schema_name="s", table_name="a", column_name="k", ordinal_position=1)
        data = self.tmpdir / "rows.json"
        out = self.tmpdir / "out"
        for rows, tables in [([row], []), ([row], ["s.a", "s.b"]), ([row, row], ["s.a"]),
                             ([dict(row, database_name=None)], ["s.a"]),
                             ([row, dict(row, column_name="v")], ["s.a"])]:
            with self.subTest(tables=tables, rows=rows):
                data.write_text(json.dumps(rows))
                res = subprocess.run([sys.executable, str(EXPORTER), "--database", "db",
                                      "--from-json", str(data), "--out-dir", str(out),
                                      "--tables", *tables], capture_output=True)
                self.assertNotEqual(res.returncode, 0)
                self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
