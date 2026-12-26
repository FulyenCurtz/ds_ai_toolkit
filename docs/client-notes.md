# Client & IDE Notes (PyCharm, VS Code × Copilot, Codex, Claude Code)

> **Purpose:** Keep vendor- and IDE-specific setup quirks out of always-on `AGENTS.md` so they never burn system tokens on every turn.

---

## 1. Cross-Tool Compatibility Matrix (Zero Double-Loading)

| Config Surface | PyCharm | VS Code | GitHub Copilot | OpenAI Codex | Claude Code |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Root `AGENTS.md` ONLY** *(canonical default)* | Native | Native | Native | Native | Native fallback *(v2.1.277+ when no `CLAUDE.md`)* |
| **1-line `CLAUDE.md` (`@AGENTS.md`)** *(optional for Claude Code `< 2.1.277`)* | Safe | Safe | ~3 tokens literal *(no `@` expansion)* | Ignored | Resolves `AGENTS.md` once |
| **`.agents/skills/<name>/SKILL.md`** *(default `--client auto`)* | Native *(Copilot / Codex)* | Native *(Copilot / Codex)* | Native | Native | **No** *(use `--client claude`)* |
| **`.claude/skills/<name>/SKILL.md`** *(`--client claude`)* | Native *(Copilot / Claude Code)* | Native *(Copilot / Claude Code)* | Native | **No** *(use `.agents/skills/`)* | Native |
| **`.github/skills/<name>/SKILL.md`** *(`--client copilot-legacy`)* | Native *(older Copilot builds)* | Native *(Copilot)* | Native | **No** | **No** |

### Hard Rules to Prevent Double-Loading
1. **Never keep both `AGENTS.md` and `.github/copilot-instructions.md`** in the same repo—GitHub Copilot loads both additively (2× instruction tokens).
2. **Never copy or symlink `CLAUDE.md` → `AGENTS.md`** while Copilot is active—Copilot loads both additively, and Git symlinks break on corporate Windows laptops. If an older Claude Code build requires `CLAUDE.md`, use the strictly 1-line `@AGENTS.md` bridge (`toolkit_sync.py install --claude-bridge`).
3. **Never duplicate skills across multiple directories** (`.agents/skills/`, `.github/skills/`, `.claude/skills/`) in the same repo—Copilot scans all three and registers duplicate slash commands. Pick **one** directory per repo (or use local overlay installs per laptop).

---

## 2. Per-Client Quick Tips

### GitHub Copilot (PyCharm, VS Code, Copilot CLI)
- **PyCharm:** Reopen Copilot Chat after installing skills so the plugin rescans. Before running `/cold-audit` or `/hostile-check`, select **Ask** mode and toggle **active-file auto-context OFF**. **Mark Excluded** on `.venv/`. Under `Settings -> Tools -> GitHub Copilot`, confirm no bloated global instruction file stacks on top of `AGENTS.md`.
- **PyCharm + Windows WSL2 caveat:** Native Windows checkouts work cleanly; projects opened across WSL2 paths can occasionally miss root `AGENTS.md` or `.agents/skills/` in the Copilot plugin.
- **VS Code:** Native `AGENTS.md` and `.agents/skills/` discovery; `# %%` cells in `analysis/*.py` run natively in the Interactive Window.
- **Copilot CLI:** Use built-in `/usage`, `/context`, and `/limits` to inspect session spend/context.
- **DLP caveat:** `.copilotignore` is unsupported and GitHub Copilot ignores JetBrains `.aiignore`. Rely on outside-repo data (`ds_utils.io`) + GitHub Copilot Content Exclusions.

### OpenAI Codex (CLI / IDE Extensions)
- Reads root `AGENTS.md` and `.agents/skills/<name>/SKILL.md` natively (`toolkit_sync.py install --client auto`).
- For `/cold-audit` and `/hostile-check`, start a **fresh read-only session** (or paste `ds_context_pack.py --with-skill cold-audit --copy`) so the reviewer has zero authoring backstory.
- Use Codex's native approval/sandbox settings rather than relying solely on markdown prose to prevent prod writes.

### Anthropic Claude Code (CLI / VS Code & JetBrains Plugins)
- **Instructions:** Claude Code `v2.1.277+` falls back to root `AGENTS.md` automatically as long as no `CLAUDE.md` or `CLAUDE.local.md` exists. On older builds, run `toolkit_sync.py install --client claude --claude-bridge` to add the 1-line `@AGENTS.md` pointer.
- **Skills:** Claude Code reads `.claude/skills/<name>/SKILL.md` natively (which GitHub Copilot also supports!). Install with `--client claude`.
- **Cold audits & cost:** Start a fresh read-only/plan session (`--permission-mode plan` or fresh chat with `--with-skill cold-audit --copy`), and use built-in `/cost` to spot-check session spend. Configure `permissions.deny` for defense-in-depth alongside outside-repo data.

### Why Vendor-Specific Hooks Are Deferred
- Hook configs differ completely across tools (`.github/hooks/*.json` vs. `.claude/settings.json` vs. Codex sandbox policies). While evaluating multiple tools, keep hard guardrails in **vendor-proof layers**: physical outside-repo data (`ds_utils.io`), read-only `ds_utils.testing` in `.venv`, and GitHub Actions (`ds-guardrails.yml`).
