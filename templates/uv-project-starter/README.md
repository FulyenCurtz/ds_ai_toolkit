# New / Migrated `uv` ML Project Starter

Use this starter for **new ML repos** (e.g., a new core model or market-specific adaptation such as Canada) or projects intentionally migrating off `requirements.txt`.

## Minimal Directory Skeleton
```text
<new-ml-repo>/
├── .python-version
├── pyproject.toml              # Based on this starter; pin immutable ds-utils tag in [tool.uv.sources]
├── uv.lock                     # Commit for cross-workstation & CI determinism
├── AGENTS.md                   # Synced via `toolkit_sync.py install --mode tracked` (<60 lines)
├── .agents/skills/             # Flat cold-audit, hostile-check, rollover (or .claude/skills/ via --client claude)
├── .github/
│   └── workflows/ci.yml        # Calls reusable ds-guardrails.yml + `uv run poe check`
├── schemas/
│   ├── GRAIN_AND_JOINS.md
│   └── <rs_schema>/<table>.yaml
├── docs/NEGATIVE_KNOWLEDGE.md
├── src/<pkg>/
├── sql/
├── analysis/                   # Plain .py scripts (optional `# %%` cells; zero *.ipynb in Git)
└── tests/
    ├── factories.py            # 10-30 row deterministic edge-case fixtures (zero prod data)
    └── invariants/             # Calls read-only ds_utils.testing referees
```

## Quick Commands
```bash
uv sync
uv run poe check
```
