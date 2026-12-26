---
name: rollover
description: "Generate a <=15-line handoff in the current session when changing operators or losing focus."
disable-model-invocation: true
---

**Do NOT call any tools, run terminal commands, or edit files on this turn.** *(Operator: stay in the current session and mode. Use this card for continuation only. Keep it out of independent reviews.)*

This session is being retired cleanly to avoid context rot and unnecessary token re-billing.

Produce a **strictly `<= 15`-line Pointer-Only Rollover Card** that I can paste as Turn 1 of a fresh session.

### Hard Rules
1. **Pointers Only — Zero Pasted Bloat:** Do NOT copy code blocks, file contents, long narratives, or unverified metrics from earlier turns. Point to exact file paths and commands so the fresh session reads live ground truth directly.
2. **Preserve Verbatim Intent:** Keep the original business, slice, or metric ask intact without widening scope.
3. **Copy-or-Abstain:** Only cite file paths, branch names, or commit SHAs that appeared verbatim in this conversation; mark anything uncertain as `[VERIFY FROM DISK]`.
4. **Preserve stops:** Carry unresolved escalations into blockers and make the pending decision the next step. The receiving session must check the live branch, HEAD and working tree before reusing observations.

### Output Format (Single Fenced Block, `<= 15` Lines)
- `Goal & Verbatim Stakeholder Intent:` 1–2 lines
- `Branch / HEAD / Fast Check Cmd:` exact branch, SHA (or `[VERIFY]`), and test command
- `Active Files (read live):` comma-separated exact paths
- `Done So Far:` 1–2 concise facts (paths/outcomes only)
- `Ruled-Out Approaches:` one line, attempt → observed failure → when to reconsider (or `None`)
- `Next Concrete Step:` 1 exact subtask
- `Open Decisions / Blockers:` any unresolved human call (or `None`)
- `Perishable Caveats:` temporary gotchas with expiry condition (or `None`)
