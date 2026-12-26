# Client Setup & Verification (PyCharm, VS Code × Copilot, Codex, Claude Code)

> **Purpose:** Keep vendor- and IDE-specific setup details out of always-on `AGENTS.md` so they never burn system tokens on every turn. Actual discovery, permissions, and policy always depend on the deployed corporate build—smoke-test locally before using project data.

---

## 1. Cross-Tool Compatibility Matrix (Zero Double-Loading)

| Config Surface | PyCharm | VS Code | GitHub Copilot | OpenAI Codex | Claude Code |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Root `AGENTS.md` ONLY** *(canonical default)* | Native | Native | Native | Native | Native fallback *(v2.1.277+ when no `CLAUDE.md`)* |
| **1-line `CLAUDE.md` (`@AGENTS.md`)** *(optional for Claude Code `< 2.1.277`)* | Safe | Safe | ~3 tokens literal *(no `@` expansion)* | Ignored | Resolves `AGENTS.md` once |
| **`.agents/skills/<name>/SKILL.md`** *(default `--client auto`)* | Native *(Copilot / Codex)* | Native *(Copilot / Codex)* | Native | Native | **No** *(use `--client claude`)* |
| **`.claude/skills/<name>/SKILL.md`** *(`--client claude`)* | Native *(Copilot / Claude Code)* | Native *(Copilot / Claude Code)* | Native | **No** *(use `.agents/skills/`)* | Native |
| **`.github/skills/<name>/SKILL.md`** *(`--client copilot-legacy`)* | Native *(older Copilot builds)* | Native *(Copilot)* | Native | **No** | **No** |

**Hard rules to prevent double-loading:**
- Never keep both `AGENTS.md` and `.github/copilot-instructions.md` (Copilot loads both additively).
- Never copy or symlink `CLAUDE.md -> AGENTS.md` while Copilot is active (double-loads in Copilot; symlinks break on Windows). Use `--claude-bridge` (strictly 1-line `@AGENTS.md`) only if needed.
- Keep **one** skill directory per repo (or use local overlay installs while evaluating clients on separate laptops).

---

## 2. Per-Client Setup & Local Smoke Tests

| Client | Documented Setup & Tips | Local Smoke Test |
| :--- | :--- | :--- |
| **[GitHub Copilot](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)** *(PyCharm, VS Code, CLI)* | Default `.agents/skills/` or `--client claude` (`--client copilot-legacy` for older builds). Reopen PyCharm Chat after install; **Mark Excluded** on `.venv/`; use `/usage`, `/context`, `/limits` in CLI. *(Note: native Windows paths work cleanly; PyCharm over WSL2 can miss root files. `.copilotignore` is unsupported and Copilot ignores PyCharm `.aiignore`.)* | Verify loaded instructions and skill list in PyCharm/VS Code settings. For cold audits in Ask mode, toggle active-file auto-context **OFF** and paste the reviewed packet. |
| **[OpenAI Codex](https://developers.openai.com/codex/skills/)** *(CLI / IDE)* | Default `.agents/skills/`. Each skill includes `agents/openai.yaml` with `policy.allow_implicit_invocation: false`. | Confirm `/cold-audit` appears in the picker or explicit `$cold-audit`, and verify an ordinary coding prompt does **not** implicitly invoke it. |
| **[Claude Code](https://code.claude.com/docs/en/memory)** *(CLI / IDE)* | Use `--client claude` for `.claude/skills/`. Direct `AGENTS.md` fallback requires v2.1.277+ (and no ancestor/local `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md`); use `--claude-bridge` if needed. Use `/cost` for session spend and `--permission-mode plan` for read-only reviews. | Confirm loaded project instructions and skill picker separately; configure `permissions.deny` alongside OS/outside-repo isolation. |

---

## 3. Before Using Project Data

1. **Start in a throwaway checkout with synthetic data.** Verify active instructions include the repo's exact fast check command. Avoid `--force` when onboarding existing repos.
2. **Verify independent review isolation.** Start a brand-new session with tools disabled where supported (note: read-only modes may still read workspace files). Confirm `/cold-audit` returns `INCOMPLETE` on a deliberately incomplete packet.
3. **Verify real security boundaries.** Ignore files, local virtual environments, and markdown prompts do **not** enforce security boundaries—enforce access via OS/outside-repo paths, sandbox settings, and read-only warehouse roles.
4. **Defer vendor-specific hooks during multi-client evaluation.** Keep hard guardrails in vendor-proof layers (`ds_utils.testing`, `ds_utils.io`, and GitHub Actions `ds-guardrails.yml`) until a single primary client is chosen.
