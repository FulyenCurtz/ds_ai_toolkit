# Research & Evidence Notes (Teammate Reference)

> **Purpose:** Distilled empirical research (2024–2026) behind the design choices in `ds_ai_toolkit` so teammates and work AI agents can evaluate every guardrail against first principles rather than preferences.

## Evidence Labeling Standard
Every document in this folder explicitly separates two categories:
1. **Reported Empirical Findings:** Published peer-reviewed papers, arXiv preprints, security advisories, or official vendor documentation (cited directly).
2. **Team Defaults / Local Hypotheses:** Practical operational cutoffs we chose (such as `<60` instruction lines, `500 KB` file size limits, `10–30` row synthetic factories, or `>80%` prompt cache targets) that are *motivated by* the research rather than proven universal constants. Adjust them whenever team experience shows a better setting.

## Contents
- **[evidence-summary.md](evidence-summary.md):** Core findings on silent ML/DS failures, reward hacking & test isolation, context-file bloat, self-attribution bias, KV prompt caching, and enterprise delivery bottlenecks.
- **[repo-architecture-guide.md](repo-architecture-guide.md):** Evidence for keeping the 3-repo topology (`ds_ai_toolkit` + `ds_utils` + project repos), AWS Redshift schema/grain engineering, DLP boundaries, and the Option-0 ledger of popular patterns intentionally rejected.
- **[eda-scripts-and-notebooks.md](eda-scripts-and-notebooks.md):** Why plain `.py` scripts (`analysis/` + optional `# %%` cells + rendered readouts) outperform `.ipynb` under AI coding agents on reproducibility, DLP, and token cost.
