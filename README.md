# Biomni on Code Ocean

Run the open-source [Biomni](https://github.com/snap-stanford/Biomni) biomedical
AI agent (Apache-2.0, Stanford SNAP lab) **inside a Code Ocean capsule** — so
scientists get Biomni's AI-driven analysis with Code Ocean's reproducibility,
provenance, governed data assets, and VPC isolation.

A scientist submits a natural-language prompt (e.g. *"Run DESeq2 differential
expression on this count matrix and make a volcano plot"*). The capsule
initializes the Biomni A1 agent, lets it plan → pick tools → write & run code,
and captures every output to `/results`. Because Biomni executes LLM-generated
code with full privileges, the capsule's sandbox is the containment layer, and
every run gets a permanent, reproducible record.

This runs two ways, **both inside Code Ocean**:

| Mode | Entry point | Use it for |
|---|---|---|
| **Batch** (headless) | `code/run` | Reproducible Run, pipeline step, or API/SDK trigger. Prompt in → `/results` out. |
| **Interactive chat** | `code/run_app.sh` → Streamlit | A Biomni-Lab-style chat UI in a **Cloud Workstation**. Open the forwarded port and talk to the agent. |

> Local runs are for development only. The agent, its LLM calls, and the datalake
> all live in the capsule. Run locally with `BIOMNI_DEMO_MODE=1` to explore the
> UI without an API key or the datalake (it simulates a run).

---

## Repository layout

```
code/
  run                  Batch entrypoint (Code Ocean Reproducible Run).
  run_app.sh           Launch the Streamlit chat UI in a Cloud Workstation.
  app.py               Streamlit UI (Tasks / Chat / Results — mirrors Biomni Lab).
  run_biomni.py        Headless orchestrator: prompt → agent → /results.
  biomni_runtime.py    Shared: datalake mounting, agent build, streaming parser.
  biomni_models.py     Model registry — every LLM provider Biomni supports.
  .streamlit/          Light theme for the UI.
  prompts/             Reusable prompt templates (DESeq2, scRNA, survival, GWAS).
  know_how/            Custom institutional know-how, auto-merged into the agent.
environment/
  Dockerfile           "lite E1" env: CO mambaforge base + Python 3.11 conda env.
  requirements.txt     Agent runtime + all LLM providers + scientific stack.
scripts/
  create_datalake_asset.py   Phase 2: register the datalake as a CO data asset.
  run_capsule.py             Phase 6: trigger the capsule + capture results via SDK.
```

---

## Models — Biomni's "multiple models"

Biomni's `get_llm()` supports eight providers. They are all curated in
[`code/biomni_models.py`](code/biomni_models.py) and surfaced in the Streamlit
**model selector** (and via `--llm` / `BIOMNI_LLM` in batch). The UI shows which
models are usable given the secrets currently set, and locks the rest.

| Provider (`source`) | Example model ids | Secret(s) needed |
|---|---|---|
| **Anthropic** (default) | `claude-opus-4-8`, `claude-sonnet-4-6`, `claude-haiku-4-5-20251001` | `ANTHROPIC_API_KEY` |
| OpenAI | `gpt-5`, `gpt-4.1`, `gpt-4o` | `OPENAI_API_KEY` |
| Azure OpenAI | `azure-<deployment>` | `OPENAI_API_KEY` + `OPENAI_ENDPOINT` |
| Gemini | `gemini-2.5-pro`, `gemini-2.0-flash` | `GEMINI_API_KEY` |
| AWS Bedrock | `us.anthropic.claude-...`, `us.meta.llama3-...` | `AWS_BEARER_TOKEN_BEDROCK` / AWS creds |
| Groq | `llama-3.3-70b-versatile` | `GROQ_API_KEY` |
| Ollama (local) | `qwen2.5:32b`, `llama3.1:70b` | — (local server) |
| Custom (OpenAI-compatible) | any | `--base-url` / `BIOMNI_CUSTOM_BASE_URL` |

**AbbVie note:** use the **Azure OpenAI** path (`azure-<deployment>` +
`OPENAI_ENDPOINT`) or a **Custom** internal gateway so prompts/data never leave
the VPC. Default model is `claude-sonnet-4-6`; override with the `BIOMNI_LLM`
secret/env var.

---

## Environment: lite vs full E1

This capsule ships a **"lite E1"** environment
([`environment/Dockerfile`](environment/Dockerfile)) that extends Code Ocean's
desktop/mambaforge base with a dedicated **Python 3.11 conda env (`biomni_e1`)** —
Biomni requires Python ≥3.11 and the CO base is 3.10. The env covers the agent,
every LLM provider, the Streamlit UI, PDF trace generation, and a working Python
scientific stack (numpy/pandas/scipy/scanpy/pydeseq2/lifelines/gseapy, …).
`pip install biomni` alone only pulls `pydantic/langchain/python-dotenv`, so
everything else is pinned explicitly in `environment/requirements.txt`.
`code/run` and `code/run_app.sh` activate `biomni_e1` automatically.

For the **full Biomni E1** (R + ~150 CLI bioinformatics tools; ~30 GB, 10+ hour
build), build the conda env in the capsule instead:

```bash
git clone https://github.com/snap-stanford/Biomni.git /opt/biomni
cd /opt/biomni/biomni_env && conda env create -f fixed_env.yml   # ~13GB, reduced
conda run -n biomni_e1 pip install biomni weasyprint streamlit
```

Then `code/run` / `code/run_app.sh` will auto-activate `biomni_e1` if present.
Start with lite; add R / CLI tools only when a specific analysis needs them.

---

## The datalake (~11 GB)

Biomni resolves its knowledge base at `{path}/biomni_data/data_lake` and
auto-downloads it on first run. Code Ocean mounts are **read-only**, so
[`biomni_runtime.prepare_datalake()`](code/biomni_runtime.py) symlinks the
mounted asset into a writable working dir and tells the agent to skip the
download. Package it once as a data asset (mount point `biomni-datalake` →
`/data/biomni-datalake`) with [`scripts/create_datalake_asset.py`](scripts/create_datalake_asset.py).
If no datalake is attached, the agent downloads it into `/results/.biomni_work`
on first run (slow, but works).

---

## Secrets (Phase 3)

Register LLM API keys as **Code Ocean secrets**; they are injected as environment
variables and read by Biomni natively — no code changes. At minimum set
`ANTHROPIC_API_KEY`. Add `OPENAI_API_KEY`/`OPENAI_ENDPOINT`, `GEMINI_API_KEY`,
etc. to unlock more models.

---

## Running it

**Batch (Reproducible Run / API):** put a prompt in `/data/user-input/prompt.txt`
(or pass `BIOMNI_PROMPT`, or the first app parameter), attach the datalake +
input data assets, and run. Outputs land in `/results`:

```
/results/summary.md  trace.pdf  steps.jsonl  figures/  tables/  code_generated/
```

Trigger from the SDK with [`scripts/run_capsule.py`](scripts/run_capsule.py)
(run → poll → capture `/results` as a governed data asset → list files).

**Interactive (Cloud Workstation):**

```bash
./code/run_app.sh           # serves Streamlit on :8501 — open the forwarded port
```

**Local dev (UI only, no key/datalake):**

```bash
pip install streamlit
BIOMNI_DEMO_MODE=1 streamlit run code/app.py
```

---

## Custom know-how & prompts

Drop markdown files in [`code/know_how/`](code/know_how/) (Biomni's know-how
format: `# Title`, `## Overview`, `## Metadata`). `build_agent()` merges them into
the agent's retrievable know-how library, so institutional standards (QC
thresholds, data conventions) shape the agent's plans. Reusable analysis prompts
live in [`code/prompts/`](code/prompts/).

---

## Security (Phase 7)

- **Isolation** — the capsule's Docker sandbox contains the LLM-generated code.
  `/code` and `/data` are read-only at run time; writes go to `/results` + scratch.
- **Network** — restrict egress to LLM endpoints + the public biomedical DBs
  Biomni queries; block the rest.
- **Resource limits** — cap CPU/RAM and set a 2–4 h timeout to stop runaway loops.
- **Audit** — Code Ocean records the exact image, code version, inputs, outputs,
  and run metadata — the provenance chain Biomni Lab (SaaS) does not provide.

---

## What only the Code Ocean UI / account owner can do

The API can run capsules and manage data assets, but **cannot** build an
environment or commit code. So these are manual steps:

1. **Build the environment** from `environment/Dockerfile` (Environment editor).
2. **Add secrets** (`ANTHROPIC_API_KEY`, …).
3. **Attach data assets** — datalake (`biomni-datalake`) and input (`user-input`).
4. **Commit/discard** any uncommitted Cloud-Workstation changes before a run.

---

## Limitations

- Open-source Biomni is **frozen ~April 2025** — behind commercial Biomni Lab on
  agent quality and tool coverage (~150 tools / 59 DBs at E1).
- LLM agents make mistakes — **review the `trace.pdf`/`steps.jsonl`**, not just
  the outputs. Know-how docs + prompt templates constrain it toward validated
  approaches.
- Every run consumes API tokens (a complex analysis can be $5–50+). Track usage.
