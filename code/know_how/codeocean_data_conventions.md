# Code Ocean Data & Output Conventions

## Overview
How data and outputs are organized when Biomni runs inside a Code Ocean capsule.
Read and write files using these locations so runs stay reproducible and Code
Ocean can capture results as governed data assets.

## Metadata
**Authors**: Code Ocean enablement
**Affiliation**: (institutional — edit for your org)
**Short Description**: Where to read inputs and write outputs in a Code Ocean capsule.
**License**: Internal use
**Commercial Use**: Yes

## Guidance

### Paths
- Input datasets are mounted read-only under `/data/` (e.g.
  `/data/user-input/`). Never attempt to write into `/data/` — it is read-only.
- The Biomni knowledge base is mounted at `/data/biomni-datalake`.
- Write ALL outputs under `/results/`. Anything written there is versioned by
  Code Ocean and can be captured as a data asset.

### Output structure (preferred)
- `/results/figures/` — plots (PNG/SVG)
- `/results/tables/`  — data tables (CSV/TSV/XLSX)
- `/results/code_generated/` — scripts you wrote
- `/results/summary.md` — a concise written summary of the analysis and findings

### Reproducibility
- Prefer deterministic operations; set random seeds where stochastic steps are
  used (e.g. clustering, train/test splits) and state the seed in the summary.
- Print the versions of key libraries you rely on so the run is auditable.
