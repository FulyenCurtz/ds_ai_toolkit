# Client setup and verification

Keep one copy of each skill. Use the default overlay while evaluating clients on separate machines. For a shared tracked installation, choose one directory and use the paste fallback for other clients. The installer checks files and Git exclusions. Actual discovery, permissions and policy depend on the deployed build.

| Client | Documented setup | Local smoke test |
| --- | --- | --- |
| [Copilot](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) | Use the default `.agents/skills/` or the Claude preset. Older builds can try `--client copilot-legacy`. GitHub documents IDE skill support in Agent mode. | Check the customization panel and skill list in the installed JetBrains or VS Code plugin. In Ask mode paste the packaged review and turn off automatic editor context where available. |
| [Codex](https://developers.openai.com/codex/skills/) | Default `.agents/skills/`. Each skill includes `agents/openai.yaml` with `policy.allow_implicit_invocation: false`. | Find the skill via the picker or explicit `$cold-audit`. Check that an ordinary coding request does not invoke it. |
| [Claude Code](https://code.claude.com/docs/en/memory) | Use `--client claude` for `.claude/skills/`. Direct AGENTS.md support requires v2.1.277+ and compatible settings. Use `--claude-bridge` for the one-line import when needed. | Check loaded instructions. Ancestor or local CLAUDE.md, .claude/CLAUDE.md and CLAUDE.local.md can suppress fallback. Check the skill picker separately. |

## Before using project data

1. Start in a throwaway checkout with synthetic data. Verify the active instructions include the project's exact fast check command. Resolve conflicting existing instructions with their owner. Avoid `--force` for onboarding.
2. Confirm the client can run the approved local checks. For an independent review, start a new session with tool access disabled where supported. Read-only modes may still read other files. If necessary use an isolated workspace with only the approved packet, no credentials and no attached files. Confirm the review returns INCOMPLETE for a deliberately incomplete packet.
3. Validate storage, network, tool and warehouse permissions with the work environment owner. Ignore files, a virtual environment and prompt instructions cannot enforce these boundaries. Restrict access at the OS, sandbox and warehouse levels. Review metadata before sharing it with a hosted model.
4. Record the verified client, version and limitations in the internal project guide. Repeat after major upgrades. If native invocation is unavailable, package the skill text with `--with-skill cold-audit` and review the generated file before pasting it.
