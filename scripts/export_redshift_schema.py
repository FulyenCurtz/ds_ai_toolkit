#!/usr/bin/env python3
"""Zero-row AWS Redshift schema exporter over SVV_ALL_COLUMNS (pure Python 3.9+ stdlib).

Generates allowlisted YAML metadata without remarks or sample values files under `schemas/<schema>/<table>.yaml`
containing ONLY column names, Redshift data types, nullability, and optional dist/sort keys
(strictly ZERO sample rows). Uses `SVV_ALL_COLUMNS` to cover native Redshift tables,
views, and Glue/Spectrum external tables without `PG_TABLE_DEF` search_path blind spots.

Modes:
  --dry-run-sql        Print the exact read-only SQL query and exit (zero DB drivers needed)
  --from-json <path>   Render YAML schema files from exported SVV_ALL_COLUMNS JSON rows
  (live)               Query Redshift directly via installed `redshift_connector`, `psycopg`,
                       or `psycopg2` using env vars or CLI flags (read-only metadata only)

Intended as a clean reference implementation ready to graduate into `ds_utils.redshift.export_schema`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_table_spec(raw: str) -> Tuple[str, str]:
    cleaned = raw.strip()
    if "." not in cleaned:
        raise ValueError(f"Expected 'schema.table' format, got: '{raw}'")
    schema, table = cleaned.split(".", 1)
    schema, table = schema.strip().lower(), table.strip().lower()
    if not IDENT_RE.match(schema) or not IDENT_RE.match(table):
        raise ValueError(f"Unsafe or invalid Redshift identifier: '{raw}'")
    return schema, table


def load_table_specs(cli_tables: Sequence[str], config_path: str) -> List[Tuple[str, str]]:
    raw_items: List[str] = list(cli_tables)
    if config_path:
        p = Path(config_path)
        if not p.is_file():
            raise FileNotFoundError(f"--config file not found: {p}")
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.split("#", 1)[0].strip()
            if stripped:
                raw_items.append(stripped)
    if not raw_items:
        raise ValueError("Provide at least one table via --tables schema.table or --config <file>.")
    seen = set()
    result: List[Tuple[str, str]] = []
    for item in raw_items:
        pair = parse_table_spec(item)
        if pair not in seen:
            seen.add(pair)
            result.append(pair)
    return result


def build_svv_columns_sql(database: str, tables: Sequence[Tuple[str, str]]) -> str:
    """Build a strictly read-only SVV_ALL_COLUMNS query for validated (schema, table) pairs."""
    predicates = [
        f"(schema_name = '{schema}' AND table_name = '{table}')"
        for schema, table in tables
    ]
    where_clause = "\n   OR ".join(predicates)
    return (
        "SELECT\n"
        "    database_name,\n"
        "    schema_name,\n"
        "    table_name,\n"
        "    column_name,\n"
        "    ordinal_position,\n"
        "    data_type,\n"
        "    is_nullable\n"
        "FROM svv_all_columns\n"
        "WHERE database_name = '" + database.replace("'", "''") + "'\n"
        "  AND (" + where_clause + ")\n"
        "ORDER BY schema_name, table_name, ordinal_position;"
    )


def build_svv_table_info_sql(database: str, tables: Sequence[Tuple[str, str]]) -> str:
    """Optional read-only SVV_TABLE_INFO query for diststyle/sortkey metadata (if permitted)."""
    predicates = [
        f"(LOWER(\"schema\") = '{schema}' AND LOWER(\"table\") = '{table}')"
        for schema, table in tables
    ]
    where_clause = "\n   OR ".join(predicates)
    return (
        "SELECT\n"
        "    LOWER(\"schema\") AS schema_name,\n"
        "    LOWER(\"table\") AS table_name,\n"
        "    diststyle,\n"
        "    sortkey1,\n"
        "    sortkey_num\n"
        "FROM svv_table_info\n"
        "WHERE \"database\" = '" + database.replace("'", "''") + "'\n"
        "  AND (" + where_clause + ");"
    )


def yaml_quote(val: str) -> str:
    return json.dumps(str(val), ensure_ascii=False)


def render_table_yaml(
    database: str,
    schema: str,
    table: str,
    columns: Sequence[Dict[str, Any]],
    table_info: Optional[Dict[str, Any]] = None,
    exported_at: Optional[str] = None,
) -> str:
    ts = exported_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Zero-row AWS Redshift metadata exported via SVV_ALL_COLUMNS (STRICTLY ZERO SAMPLE ROWS)",
        "# Reminder: Redshift PK/UNIQUE/FK constraints are UNENFORCED planner hints — verify grain in GRAIN_AND_JOINS.md.",
        f"database: {yaml_quote(database)}",
        f"schema: {yaml_quote(schema)}",
        f"table: {yaml_quote(table)}",
        f"exported_at_utc: {yaml_quote(ts)}",
    ]
    if table_info:
        if table_info.get("diststyle"):
            lines.append(f"diststyle: {yaml_quote(str(table_info['diststyle']))}")
        if table_info.get("sortkey1"):
            lines.append(f"sortkey1: {yaml_quote(str(table_info['sortkey1']))}")
    lines.append("columns:")
    sorted_cols = sorted(columns, key=lambda c: int(c.get("ordinal_position") or 0))
    for col in sorted_cols:
        cname = str(col["column_name"])
        dtype = str(col.get("data_type") or "unknown")
        nullable = {"YES": "true", "NO": "false", "": "null"}.get(
            str(col.get("is_nullable") or "").upper(), "null"
        )
        entry = f"  - name: {yaml_quote(cname)}\n    type: {yaml_quote(dtype)}\n    nullable: {nullable}"
        lines.append(entry)
    return "\n".join(lines) + "\n"


def write_schema_yamls(
    rows: Iterable[Dict[str, Any]],
    out_dir: Path,
    database: str,
    tables: Sequence[Tuple[str, str]],
    table_info_map: Optional[Dict[Tuple[str, str], Dict[str, Any]]] = None,
) -> List[Path]:
    # Only allowlisted identifiers may become paths, even for a broad offline catalog.
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = {key: [] for key in tables}
    for row in rows:
        if not isinstance(row, dict) or not row.get("database_name"):
            raise ValueError("Every input row must identify database_name.")
        if row["database_name"] != database:
            continue
        key = (row["schema_name"], row["table_name"])
        if key in grouped:
            grouped[key].append(row)

    # Validate the entire request before changing any files.
    planned: Dict[Path, str] = {}
    for (schema, table), cols in sorted(grouped.items()):
        if not cols:
            raise ValueError(f"No metadata for requested table {schema}.{table}")
        names = [col["column_name"] for col in cols]
        positions = [int(col["ordinal_position"]) for col in cols]
        if (not all(isinstance(n, str) and n.strip() for n in names)
                or len(set(names)) != len(cols) or len(set(positions)) != len(cols)
                or min(positions) < 1):
            raise ValueError(f"Invalid or duplicate column metadata for {schema}.{table}")
        path = out_dir / schema / f"{table}.yaml"
        if path.is_symlink() or out_dir.resolve() not in path.resolve().parents:
            raise ValueError("Schema output must stay inside the selected directory")
        if path.exists() and f"database: {yaml_quote(database)}" not in path.read_text(encoding="utf-8").splitlines():
            raise ValueError(f"Existing {path} has a different or unknown database. Review before replacing.")
        info = (table_info_map or {}).get((schema, table))
        planned[path] = render_table_yaml(database, schema, table, cols, table_info=info)

    written: List[Path] = []
    for path, content in planned.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        written.append(path)
    return written


def fetch_live_redshift(
    tables: Sequence[Tuple[str, str]],
    host: str,
    port: int,
    database: str,
    user: str,
    password: str,
    include_table_info: bool,
) -> Tuple[List[Dict[str, Any]], Dict[Tuple[str, str], Dict[str, Any]]]:
    conn = None
    driver = ""
    try:
        import redshift_connector  # type: ignore

        conn = redshift_connector.connect(
            host=host, port=port, database=database, user=user, password=password
        )
        driver = "redshift_connector"
    except ImportError:
        try:
            import psycopg  # type: ignore

            conn = psycopg.connect(
                host=host, port=port, dbname=database, user=user, password=password
            )
            driver = "psycopg"
        except ImportError:
            try:
                import psycopg2  # type: ignore

                conn = psycopg2.connect(
                    host=host, port=port, dbname=database, user=user, password=password
                )
                driver = "psycopg2"
            except ImportError as exc:
                raise RuntimeError(
                    "No Redshift DB driver found (tried redshift_connector, psycopg, psycopg2). "
                    "Use --dry-run-sql or --from-json <exported_rows.json>, or run inside an environment with your Redshift driver."
                ) from exc

    col_sql = build_svv_columns_sql(database, tables)
    col_rows: List[Dict[str, Any]] = []
    info_map: Dict[Tuple[str, str], Dict[str, Any]] = {}

    try:
        cur = conn.cursor()
        cur.execute(col_sql)
        headers = [d[0].lower() for d in cur.description]
        for tup in cur.fetchall():
            col_rows.append(dict(zip(headers, tup)))

        if include_table_info:
            try:
                cur.execute(build_svv_table_info_sql(database, tables))
                iheaders = [d[0].lower() for d in cur.description]
                for tup in cur.fetchall():
                    rec = dict(zip(iheaders, tup))
                    info_map[(str(rec["schema_name"]).lower(), str(rec["table_name"]).lower())] = rec
            except Exception as exc:
                print(
                    f"NOTE: Skipping SVV_TABLE_INFO ({driver}: {exc}); column metadata still exported.",
                    file=sys.stderr,
                )
    finally:
        conn.close()

    return col_rows, info_map


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Zero-row AWS Redshift metadata exporter over SVV_ALL_COLUMNS."
    )
    parser.add_argument(
        "--tables",
        nargs="*",
        default=[],
        help="Allowlisted tables in schema.table format (recommended: 5-15 tables per project)",
    )
    parser.add_argument("--config", default="", help="Optional newline-separated file of schema.table entries")
    parser.add_argument("--out-dir", default="schemas", help="Output directory (default: schemas)")
    parser.add_argument(
        "--dry-run-sql",
        action="store_true",
        help="Print the exact read-only SVV_ALL_COLUMNS SQL and exit without connecting",
    )
    parser.add_argument(
        "--from-json",
        default="",
        help="Render YAML files from a JSON list of SVV_ALL_COLUMNS row dicts (offline / wrapper mode)",
    )
    parser.add_argument("--include-table-info", action="store_true", help="Also query SVV_TABLE_INFO for dist/sort keys")
    parser.add_argument("--host", default=os.environ.get("REDSHIFT_HOST", ""))
    parser.add_argument("--port", type=int, default=int(os.environ.get("REDSHIFT_PORT", "5439")))
    parser.add_argument("--database", default=os.environ.get("REDSHIFT_DATABASE", ""))
    parser.add_argument("--user", default=os.environ.get("REDSHIFT_USER", ""))
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        tables = load_table_specs(args.tables, args.config)
        database = args.database.strip()
        if not database or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", database):
            raise ValueError("Specify a simple database identifier via --database or REDSHIFT_DATABASE.")
        if args.from_json:
            rows = json.loads(Path(args.from_json).read_text(encoding="utf-8-sig"))
            if not isinstance(rows, list):
                raise ValueError("--from-json must contain a JSON array of row objects.")
            written = write_schema_yamls(rows, Path(args.out_dir), database, tables)
            print(f"Wrote {len(written)} zero-row Redshift schema YAML(s) to {args.out_dir}.")
            return 0

        if args.dry_run_sql:
            print(build_svv_columns_sql(database, tables))
            if args.include_table_info:
                print("\n-- Optional SVV_TABLE_INFO query:\n" + build_svv_table_info_sql(database, tables))
            return 0

        if not args.host or not args.database or not args.user:
            raise ValueError(
                "Missing Redshift connection parameters (--host/--database/--user or REDSHIFT_* env vars). "
                "Prefer AWS IAM/SSO auth in ds_utils.redshift, or use --dry-run-sql / --from-json."
            )
        password = os.environ.get("REDSHIFT_PASSWORD", "")
        rows, info_map = fetch_live_redshift(
            tables, args.host, args.port, database, args.user, password, args.include_table_info
        )
        written = write_schema_yamls(rows, Path(args.out_dir), database, tables, table_info_map=info_map)
        print(f"Exported {len(written)} zero-row Redshift schema YAML(s) into {args.out_dir}.")
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
