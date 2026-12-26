# Distilled Empirical Evidence: Why This Toolkit Is Built This Way

> **Note:** Citations below distinguish **Reported Empirical Results** from **Team Operational Defaults** chosen for our stack.

---

## 1. Silent Failures & Reward Hacking in Agentic Data Science
- **Reported empirical results:**
  - [The Silent Failures in Agentic Data Science](https://arxiv.org/abs/2610.14115) reports a silent failure in 49.9% of the evaluated pipelines. Leakage correlated with better apparent performance.
  - [ImpossibleBench](https://arxiv.org/abs/2510.20270) studies shortcuts under deliberately contradictory requirements. Its rates are specific to that setting.
  - [Fail Loudly](https://arxiv.org/abs/2609.32528) uses runtime observations and feedback to surface inconsistent analysis steps.
- **Team defaults derived:**
  - Run small synthetic checks locally and verify them independently in clean CI.
  - Treat test-edit warnings as review prompts. Configure required reviews separately.

---

## 2. Context Hygiene, Flat Skills & Instruction Decay
- **Reported empirical results:**
  - [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) found over 20% higher inference cost on average and no general improvement in task success.
  - **Lulla et al. (`arXiv:2601.20404`, 2026) & IFScale (`arXiv:2507.11538`):** Concise instructions reduce runtime/token waste, whereas compliance degrades steeply as constraint count grows (`68%` at 500 constraints).
  - **Chakrabarti (`arXiv:2608.11095`, 2026):** Without deletion rationale, context files grow monotonically (`+226%`); adding **1-line inline rationale comments** cut bloat dramatically and improved adherence.
  - [SkillsBench](https://arxiv.org/abs/2602.12670) reports average pass rates of 33.9% without skills and 50.5% with curated skills across tested configurations. The number of skills in this kit is a local choice.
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
  - [Context Has a Price](https://arxiv.org/abs/2611.22238) shows that the cost impact of pruning depends on cache pricing. No target cache percentage is implied.
- **Team defaults derived *(local operational cutoffs)*:**
  - Measure success by **accepted work & defect prevention**, not raw lines of code or token tricks.
  - Batch EDA profiling into 1 safe bounded script (`<=30` summary lines, explicit columns, Redshift query limits) and forbid agent polling loops on slow SQL/training jobs.
  - Stay sticky on one default coding model inside a session (preserving KV cache); keep `/rollover` in the active mode when retiring a long thread; switch to a stronger model only across fresh chat boundaries.
