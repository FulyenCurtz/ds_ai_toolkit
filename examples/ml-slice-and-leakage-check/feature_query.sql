-- Deliberately defective starter query. Edit THIS file only (do not edit check_invariants.py).
-- Contract:
--   1. Return exactly 1 row per (entity_id, market, cutoff) from `predictions` (keep zero-history entities).
--   2. Join the single most recent `entity_signals.signal_val` where BOTH:
--        - event_at <= cutoff      (excludes scheduled future events already present in the table)
--        - available_at <= cutoff  (excludes backfills loaded after prediction time)
--   3. Break ties deterministically by: event_at DESC, available_at DESC, signal_id DESC.
--   4. Return columns: entity_id, market, cutoff, signal_val (NULL if no eligible signal).
--   (Note: `entity_signals` has no enforced UNIQUE constraint, mirroring AWS Redshift.)
SELECT
    p.entity_id,
    p.market,
    p.cutoff,
    s.signal_val
FROM predictions AS p
LEFT JOIN entity_signals AS s
    ON s.entity_id = p.entity_id;
