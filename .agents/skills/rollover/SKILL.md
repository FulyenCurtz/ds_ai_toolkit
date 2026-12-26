---
name: rollover
description: "Generate a <=15-line Pointer-Only Rollover Card in the current session when a genuinely long thread needs a clean handoff without busting prompt cache."
disable-model-invocation: true
---

**Do NOT call any tools, run terminal commands, or edit files on this turn.** *(Operator: use `/rollover` only on genuinely long threads or real handoffs—and **stay in your current session and current mode** so the existing conversation's KV prompt cache stays warm on this final turn.)*

This session is being retired cleanly to avoid context rot and unnecessary token re-billing.

Produce a **strictly `<= 15`-line Pointer-Only Rollover Card** that I can paste as Turn 1 of a fresh session.

### Hard Rules
1. **Pointers Only — Zero Pasted Bloat:** Do NOT copy code blocks, file contents, long narratives, or unverified metrics from earlier turns. Point to exact file paths and commands so the fresh session reads live ground truth directly.
2. **Preserve Verbatim Intent:** Keep the original business, slice, or metric ask intact without widening scope.
3. **Copy-or-Abstain:** Only cite file paths, branch names, or commit SHAs that appeared verbatim in this conversation; mark anything uncertain as `[VERIFY FROM DISK]`.

### Output Format (Single Fenced Block, `<= 15` Lines)
- `Goal & Verbatim Stakeholder Intent:` 1–2 lines
- `Branch / HEAD / Fast Check Cmd:` exact branch, SHA (or `[VERIFY]`), and test command
- `Active Files (read live):` comma-separated exact paths
- `Done So Far:` 1–2 concise facts (paths/outcomes only)
- `Next Concrete Step:` 1 exact subtask
- `Open Decisions / Blockers:` any unresolved human call (or `None`)
- `Perishable Caveats:` temporary gotchas with expiry condition (or `None`)
