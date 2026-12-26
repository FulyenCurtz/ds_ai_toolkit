# GRAIN_AND_JOINS.md — Verified Redshift Table Grain & Safe Join Rules

> **Why this file exists:** AWS Redshift treats `PRIMARY KEY`, `UNIQUE`, and `FOREIGN KEY` constraints as **unenforced planner hints**. Never infer join safety from DDL alone—document verified entity grain, safe join keys, and forbidden fan-out paths here.
> Pair this file with zero-row column YAMLs exported into `schemas/<schema>/<table>.yaml` via `scripts/export_redshift_schema.py` (or `ds_utils.redshift.export_schema`).

---

## Core Project Tables (Replace With Your 5–15 Active Tables)

| Table | Verified Grain | Owner | Join target, keys and expected cardinality | Sort / Partition Filter (Required) | Invalidation / Review Trigger |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `analytics.fact_orders` | 1 row per `(order_id, line_item_id)` | Data Eng | Many order lines to one customer snapshot on (customer_id, order_date = as_of_date), after validating snapshot uniqueness | `order_date >= ...` | Any schema change on `order_status` or refund restatement logic |
| `analytics.snap_customer_features` | 1 row per `(customer_id, as_of_date)` | DS / Eng | One row per (customer_id, as_of_date) after availability filtering | `as_of_date BETWEEN ...` | Backfill pipeline migration |

## Forbidden / High-Risk Joins (Silent Fan-Out Traps)
- `[EXAMPLE]` Never join `fact_orders` directly to `fact_shipments` on `order_id` alone (1:N split shipments fan out order revenue)—aggregate shipments to `order_id` grain first.
- `[EXAMPLE]` Never join point-in-time training spines to latest-state `dim_*` overwrite tables without an explicit `available_at <= cutoff` snapshot filter.

## Regional / Market Conventions
- **Timestamps:** `[Document UTC vs. local market cutoff rules — e.g., JP JST / CA local calendar boundaries]`
- **Currency & Units:** `[Document whether monetary columns are local currency or normalized USD]`
