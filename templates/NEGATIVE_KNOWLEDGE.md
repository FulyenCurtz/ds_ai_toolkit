# NEGATIVE_KNOWLEDGE.md — Known Data, Market & Modeling Traps

> **Rules:**
> - Keep this file `<= 1` page (~25 bullets). Record ONLY **non-inferable traps** a sharp senior DS would still get burned by on Try #1.
> - **Permanent traps** carry no expiry tag — and once verified, **graduate them** into shared team docs, `schemas/GRAIN_AND_JOINS.md`, or an executable test in `tests/invariants/` so knowledge doesn't stay siloed.
> - **Temporary workarounds** MUST carry a checkable expiry tag (`<!--perishable: YYYY-MM-DD | expiry: <condition>-->`) and be deleted or archived once resolved so stale rules never tax future AI turns.

---

## Redshift Warehouse, Grain & Timezone Traps
- `[EXAMPLE — replace per repo]` **`fact_orders.order_ts` vs. `dim_customer.signup_ts`:** One is UTC, one is local market time—convert explicitly before window joins (critical for JP/CA market slices).
- `[EXAMPLE — replace per repo]` **Unenforced Redshift keys:** `dim_sku_inventory` occasionally receives duplicate `(sku_id, snapshot_date)` rows during restatement—deduplicate by `updated_at DESC` before joining.

## Market, Segment & Labeling Traps
- `[EXAMPLE — replace per repo]` **Slow-mover stockout censoring:** Zero daily units sold during `in_stock_flag = false` represents stockout censoring, not zero true demand—filter or model censoring explicitly.
- `[EXAMPLE — replace per repo]` **Regional feature sparsity:** Feature `loyalty_tier_v2` has ~95% coverage in US but <40% coverage in JP/CA—run `assert_market_feature_coverage` before reusing US feature configs.

## Leakage & Backfill Traps
- `[EXAMPLE — replace per repo]` **Restated / overwrite tables:** `dim_customer_score` is overwritten nightly; point-in-time training joins MUST use the snapshot table filtered on `event_at <= cutoff AND available_at <= cutoff`.

## Temporary Workarounds (`perishable` — Delete When Condition Clears)
- `[EXAMPLE — replace or delete]` Exclude `order_date >= current_date - 2` on `fact_returns` until warehouse lag ticket `DATA-1234` closes. <!--perishable: 2026-12-25 | expiry: DATA-1234 closed-->

## Failed Modeling Dead Ends (Do Not Repeat Blindly)
- `[EXAMPLE — replace or delete]` Unsmoothed target encoding on high-cardinality SKU IDs degraded OOT WAPE on slow-moving SKUs—do not retry without hierarchical shrinkage.
