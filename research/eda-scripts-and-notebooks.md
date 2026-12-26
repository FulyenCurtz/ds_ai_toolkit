# Plain `.py` EDA Scripts vs. `.ipynb` Under AI Coding Agents

> **Bottom line:** Our team's existing habit of writing plain `.py` scripts inside `analysis/` (rather than committing `.ipynb` notebooks) is a **major advantage** in AI-assisted Data Science. Keep `.ipynb` banned from Git, and optionally layer `# %%` (`py:percent`) cell markers inside `analysis/*.py` when interactive visual iteration helps.

---

## 1. Why `.ipynb` Fails Under AI Coding Agents

- **Pre-AI reproducibility baseline (reported empirical results):** Large audits found only **24.1%** of GitHub notebooks ran error-free and **4.0%–5.6%** reproduced outputs (Pimentel et al., MSR 2019; Samuel & Mietchen, *GigaScience* 2024); ~73% failed linear replay due to out-of-order hidden kernel state (Wang et al., ASE 2020).
- **Worse under AI agents (2024–2026):**
  - **Token bombs:** Embedded base64 PNG plots and HTML DataFrame previews easily inflate a single `.ipynb` by **10x–20x** (10k–250k+ tokens per plot), repeatedly re-billed across agent turns.
  - **Corrupt / silent agent edits:** Upstream issues across VS Code, PyCharm, and CLI coding agents document broken JSON escaping, desynced cell indices, and silent non-persisted edits on `.ipynb`.
  - **Fail-open DLP:** `df.head()` previews and tracebacks remain embedded inside JSON/base64 blobs; client-side `nbstripout` hooks fail open on a single misconfigured laptop.
  - **Autopilot PR reviews:** Multi-thousand-line JSON diffs mask silent join fan-out and leakage bugs.

---

## 2. Keeping Interactive Speed Without `.ipynb`

Blanket "batch `.py` only" policies can slow exploratory work over heavy Redshift pulls and tempt analysts into unversioned local scratchpad notebooks. The high-ROI middle ground fits our team's exact existing layout:

| Layer | Format | Why It Works |
| :--- | :--- | :--- |
| **Production ML & Feature Pipelines (`src/`, `sql/`)** | Modular, tested `.py` + parameterized `.sql` | Clean diffs, deterministic `pytest` invariants, zero interactive state. |
| **EDA & Slice Troubleshooting (`analysis/*.py`)** | Plain `.py` with optional **`# %%` (`py:percent`)** cell markers | Spotless line-level Git diffs, zero embedded PII/outputs, native stateful interactive cells + inline plots in **both PyCharm Code Cells and VS Code Interactive Window**. For slow Redshift pulls (>30s), cache the extract once outside Git via `ds_utils.io`, then iterate interactively. |
| **Stakeholder Readouts** | Clean top-to-bottom rerun (`python analysis/eda.py` or optional `quarto render analysis/eda.py`) | Forces fresh top-to-bottom execution before presenting numbers; exports code-folded HTML/Markdown off-Git or to internal docs. |
| **Optional Future Evaluation (`marimo`)** | Pure `.py` reactive DAG (`@app.cell`) | Strong reactive determinism and zero embedded outputs, but single-definition variable rules fight imperative DS habits and the JetBrains plugin requires PyCharm 2026.1+. Treat as an optional future opt-in rather than a Day-1 requirement. |
