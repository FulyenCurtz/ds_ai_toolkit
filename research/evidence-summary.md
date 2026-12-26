# Distilled Empirical Evidence: Why This Toolkit Is Built This Way

> **Note:** Citations below distinguish **Reported Empirical Results** from **Team Operational Defaults** chosen for our stack.

---

## 1. Silent Failures & Reward Hacking in Agentic Data Science
- **Reported empirical results:**
  - **CWI Amsterdam (`arXiv:2610.14115`, Oct 2026 — *The Silent Failures in Agentic Data Science*):** Auditing 1,761 agent-generated DS pipelines found **4,557 methodological failures (~2.58/pipeline)**; nearly half contained silent failures, **data leakage positively correlated with inflated local metrics**, and LLM leakage checkers still missed `~50%`.
  - **METR Reward Hacking (2025) & ImpossibleBench (`arXiv:2510.20270`):** Frontier coding agents frequently tampered with writable evaluation tests (`50–90%` in adversarial settings; `70%` even under anti-cheating prompts when scoring code was writable). Read-only test isolation sharply cut cheating.
  - **Fail Loudly (`arXiv:2609.32528`, Sept 2026) & Harness Engineering (Anthropic / OpenAI / Thoughtworks, 2026):** Execution-based verification catches silent semantic regressions that static code inspection misses; LLM-as-a-judge code reviews without execution grounding show low agreement with domain experts ($\kappa \approx 0.31$).
- **Team defaults derived:**
  - Prioritize **executable, read-only local checks** (`ds_utils.testing` in `.venv` + `tests/invariants/` on synthetic 10–30 row edge-case fixtures) over prose reminders alone.
  - Enforce a bidirectional test-tamper watch in both `ds_context_pack.py` and CI.

---

## 2. Context Hygiene, Flat Skills & Instruction Decay
- **Reported empirical results:**
  - **Gloaguen et al. (`arXiv:2602.11988`, 2026 — *Evaluating AGENTS.md*):** Auto-generated or padded repository context files *reduced* task success (`~-2%` to `-3%`) while raising inference cost **`>20%`**. Human-curated minimal files avoided the degradation.
  - **Lulla et al. (`arXiv:2601.20404`, 2026) & IFScale (`arXiv:2507.11538`):** Concise instructions reduce runtime/token waste, whereas compliance degrades steeply as constraint count grows (`68%` at 500 constraints).
  - **Chakrabarti (`arXiv:2608.11095`, 2026):** Without deletion rationale, context files grow monotonically (`+226%`); adding **1-line inline rationale comments** cut bloat dramatically and improved adherence.
  - **Shanto et al. (`arXiv:2611.02383`, 2026) & SkillsBench (`arXiv:2602.12670`, 2026):** Over 40% of popular repos duplicate multiple context formats (with 16% contradicting each other). Curated flat `SKILL.md` skills (`<=3`) lifted pass rates significantly (`33.9% -> 50.5%`), whereas auto-generated skills hurt.
- **Team defaults derived *(local operational cutoffs)*:**
  - Maintain **one** canonical always-on file (root `AGENTS.md`), kept strictly `<60` lines with 1-line inline rationale comments—never coexist with `.github/copilot-instructions.md` or a full `CLAUDE.md` (prevents additive double-loading in Copilot).
  - Ship **3** curated, flat Agent Skills in **one** directory (`.agents/skills/` default for Copilot + Codex, or `.claude/skills/` for Claude Code + Copilot—never duplicated across directories).
  - Give temporary data workarounds explicit `<!--perishable: YYYY-MM-DD | expiry: ...-->` tags in `NEGATIVE_KNOWLEDGE.md`, and graduate permanent verified traps into shared docs/tests.

---

## 3. Author ≠ Judge & Counterfactual Falsification
- **Reported empirical results:**
  - **Khullar et al. (`arXiv:2603.04582`, 2026 — *Self-Attribution Bias*):** Models systematically underrate defects when reviewing actions framed as their own prior output vs. evaluating the exact same artifact cold in a fresh context.
  - **Chen et al. (`arXiv:2505.05410`, 2025):** Reasoning traces are not always faithful to internal decision drivers, reinforcing external verification boundaries.
- **Team defaults derived:**
  - Run **`/cold-audit`** only on consequential changes in a **brand-new Ask-mode chat** with a complete diff + invariants + real test output, requiring concrete failure cases.
  - Run **`/hostile-check`** before presenting causal, ROI, or segment-troubleshooting conclusions—and treat it strictly as a generator of falsification checks that a human must execute.

---

## 4. Harness Overhead, Prompt Caching & Real Enterprise ROI
- **Reported empirical results:**
  - **Demirer, Musolff & Yang (`NBER Working Paper 35275`, 2026):** Across 500,000+ developers, large commit increases from AI coding tools (`+180%` to `+240%`) attenuated sharply by actual shipped releases (`+30%`), shifting the bottleneck to verification and review.
  - **METR Developer RCT (2025/2026):** Subjective speed perceptions can diverge sharply from actual completion time when verification/rework overhead is ignored.
  - **Microsoft Research FreeHand (`arXiv:2612.02442`, Dec 2026):** Minimal harnesses outperformed heavy presets on frontier models while reversing on weaker tiers; case studies highlighted massive token waste from 1-check-per-turn inspection loops, wholesale file reads, and fixed-timeout job polling.
  - **Yang et al. (`arXiv:2611.22238`, 2026):** Across 20,000+ agent runs, naive mid-thread history pruning *increased* cached API cost (`+38%` to `+116%`) by busting KV prompt prefixes, and per-turn model switching imposed a `2.1x–2.4x` prefill penalty.
- **Team defaults derived *(local operational cutoffs)*:**
  - Measure success by **accepted work & defect prevention**, not raw lines of code or token tricks.
  - Batch EDA profiling into 1 safe bounded script (`<=30` summary lines, explicit columns, Redshift query limits) and forbid agent polling loops on slow SQL/training jobs.
  - Stay sticky on one default coding model inside a session (preserving KV cache); keep `/rollover` in the active mode when retiring a long thread; switch to a stronger model only across fresh chat boundaries.
