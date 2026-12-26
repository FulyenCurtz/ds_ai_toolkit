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
                "--tables",
                "analytics.fact_orders",
                "analytics.snap_customer_features",
                "--dry-run-sql",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("FROM svv_all_columns", res.stdout)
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
                "schema_name": "analytics",
                "table_name": "fact_orders",
                "column_name": "order_id",
                "ordinal_position": 1,
                "data_type": "bigint",
                "is_nullable": "NO",
                "remarks": "Primary order identifier (unenforced in Redshift)",
            },
            {
                "schema_name": "analytics",
                "table_name": "fact_orders",
                "column_name": "market_code",
                "ordinal_position": 2,
                "data_type": "character varying(8)",
                "is_nullable": "YES",
                "remarks": "",
            },
        ]
        in_json = self.tmpdir / "svv_rows.json"
        in_json.write_text(json.dumps(sample_rows), encoding="utf-8")
        out_dir = self.tmpdir / "schemas"

        res = subprocess.run(
            [
                sys.executable,
                str(EXPORTER),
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
        self.assertIn("name: order_id", content)
        self.assertIn("nullable: false", content)
        self.assertIn("name: market_code", content)
        self.assertIn("nullable: true", content)


if __name__ == "__main__":
    unittest.main()
