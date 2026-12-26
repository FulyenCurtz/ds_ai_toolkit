# Daily Workflow Playbook (3 Habits, Multi-IDE)

> **Audience:** Data Scientists working on core ML models (churn, demand forecasting, recommendations), slice troubleshooting, and market adaptations across **PyCharm or VS Code** using **GitHub Copilot, OpenAI Codex, or Claude Code**.

---

## 1. The Stakes Gate (Skip Ceremony on Small Work)

| Stakes | Typical Work | Workflow | Skills to Use |
| :--- | :--- | :--- | :--- |
| **Low** | Ad-hoc Redshift pull, plot tweak, small utility cleanup | 1 short thread, sanity-check row counts/tests, ship. | *(None — skip all audits)* |
| **Medium** | Feature transform, Redshift SQL change, model refactor, slice fix | Ground on `schemas/` + `NEGATIVE_KNOWLEDGE.md` → implement + run fast local invariants (`pytest -q`) → pack diff → fresh read-only audit. | **`/cold-audit`** |
| **High** | Prod model promotion, new market adaptation (e.g., Canada), exec/Finance ROI or segment diagnosis | Same as Medium **plus** adversarial falsification of the headline claim (and **execute** the proposed checks yourself). | **`/cold-audit`** + **`/hostile-check`** |

---

## 2. Quick-Reference Matrix for the 3 Agent Skills

| Skill | When to Run | Session & Mode | What to Provide |
| :--- | :--- | :--- | :--- |
| **`/cold-audit`** | Before opening/merging a Medium or High PR | **Brand-new read-only / no-tools session** *(see [client-notes.md](client-notes.md))* | `.ds-toolkit/out/audit_packet.md` (or 1-paste via `ds_context_pack.py --with-skill cold-audit`) |
| **`/hostile-check`** | Before presenting an EDA insight, segment root-cause, or ROI readout | **Brand-new read-only / no-tools session** *(see [client-notes.md](client-notes.md))* | Headline claim + slice/cohort definitions + aggregate numbers (**zero raw PII**) |
| **`/rollover`** | Real handoff or loss of focus | **Same session, same mode** | Current revision, failed approaches, next step and blockers. After three repeats, stop and escalate. Carry the stop across sessions. |

> **Why no separate `/option-0` skill?** Asking *"what's the simplest compliant fix, including doing nothing or deleting code?"* is already built into root `AGENTS.md` §1 so you don't need an extra slash command.

---

## 3. Everyday Walkthrough: Troubleshooting a Model Slice or Adapting a Market

1. **Ground the agent before editing:** Point it to `schemas/GRAIN_AND_JOINS.md`, the relevant zero-row `schemas/<schema>/<table>.yaml`, and `docs/NEGATIVE_KNOWLEDGE.md` (or `.ds-toolkit/NEGATIVE_KNOWLEDGE.md`).
2. **Batch profiling safely:** If you need a warehouse sanity check, ask for **one compact Python/SQL profiling script** printing `<= 30` summary lines with explicit columns (no `SELECT *`) and selective date/sort-key filters and approved warehouse limits—never 1 check per turn.
3. **Run slow jobs outside the agent loop:** If a Redshift query or training run takes more than ~1 minute, run it in your own terminal (or detached to a log file) instead of letting the agent poll in a loop.
4. **Verify deterministically first:** Run your local invariant & slice tests (`pytest -q tests/invariants/`, or `uv run poe check` on `uv` repos). Let the agent fix implementation bugs; **require human review** before changing any test assertion, metric definition, or slice threshold.
5. **Run a 1-shot cold audit (Medium/High only):**
   Keep the original request in `--intent`. State approved scope neutrally, for example “US only for v1. Canada is scheduled separately.” Put testable requirements in `--invariants` and omit the author's defense of the implementation.

   ```bash
   python .ds-toolkit/ds_context_pack.py \
     --base main \
     --intent "Verbatim business/model requirement" \
     --invariants "grain=1 row per entity_id + cutoff; no future/backfill leakage; target slice + global guardrail" \
     --eval-note "pytest: 18 passed; target slice WAPE 0.41->0.29, global WAPE 0.14->0.14" \
     --with-skill cold-audit
   ```
   Review the file locally. Compare omissions with the actual changes and verify test results against this revision. A changed `GRAIN_AND_JOINS.md` requires separate review and keeps the packet `INCOMPLETE`. Moves count as a deletion and an addition. Ordinary Markdown can still be omitted. Never treat an incomplete packet as approval.

   If a specific check depends on nearby code, try `--context-lines 8` instead of the default 3. The 4,000 estimated-token budget still applies. Recheck truncation and sensitive content. Wider context cannot supply an unchanged file or guarantee a complete SQL query.

   Paste approved content into a fresh isolated session following [client-notes.md](client-notes.md). Verify each significant finding with a concrete case. `Findings: None` is valid even when evidence is missing. Check the verdict separately.
6. **Graduate newly discovered traps:** If you uncovered a permanent warehouse or market quirk (e.g., Japan timezone offset, stockout censoring flag, Canada currency conversion), add 1 bullet to `NEGATIVE_KNOWLEDGE.md`—and promote verified permanent traps into shared team docs or tests.

---

## 4. Per-IDE & Per-Agent Setup

See **[docs/client-notes.md](client-notes.md)** for client-specific discovery checks and fallbacks.
- **Single-model default:** Stick to one approved default coding model inside a session (mid-thread model switching busts KV prompt caches). Only switch to a stronger reasoning model across fresh session boundaries (e.g., `/cold-audit` or `/hostile-check`).
