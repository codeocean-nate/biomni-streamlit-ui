#!/usr/bin/env python3
"""
Biomni agent orchestrator for Code Ocean — headless / batch mode.

Reads a natural-language prompt, runs the Biomni A1 agent to completion, and
captures everything to /results so Code Ocean can version it and capture it as a
governed data asset:

    /results/
        summary.md          - the agent's final answer (its <solution>)
        trace.pdf           - full conversation history (reasoning, code, output)
        trace.md            - markdown trace (fallback / source for the PDF)
        steps.jsonl         - structured trajectory (one JSON object per step)
        code_generated/     - every code block the agent wrote
        figures/ tables/    - plots and data files the agent produced

This is the path a Reproducible Run / pipeline step executes. For interactive
use, run app.py (Streamlit) in a Cloud Workstation instead.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import sys
from pathlib import Path

from biomni_models import DEFAULT_MODEL_ID
from biomni_runtime import AgentConfig, build_agent, iter_steps


def resolve_prompt(args) -> str:
    """Prompt precedence: --prompt > --prompt-file > first *.txt in --input."""
    if args.prompt:
        return args.prompt.strip()
    if args.prompt_file and os.path.exists(args.prompt_file):
        return Path(args.prompt_file).read_text().strip()
    txts = sorted(glob.glob(os.path.join(args.input, "*.txt")))
    if txts:
        print(f"Using prompt from {txts[0]}")
        return Path(txts[0]).read_text().strip()
    raise SystemExit(
        "No prompt provided. Pass --prompt, --prompt-file, or place a .txt file "
        f"in the input directory ({args.input})."
    )


def organize_outputs(output_dir: str) -> None:
    """Sort agent-produced files into typed subfolders under output_dir.

    Also collects output files from .biomni_exec (where TMPDIR is pointed so
    Biomni's code executor writes there instead of /tmp).
    """
    buckets = {
        "figures": ("*.png", "*.jpg", "*.jpeg", "*.svg", "*.pdf"),
        "tables": ("*.csv", "*.tsv", "*.xlsx", "*.parquet"),
        "code_generated": ("*.py", "*.r", "*.R", "*.sh"),
    }
    keep = {"summary.md", "trace.md", "trace.pdf", "steps.jsonl"}

    # Hoist files from .biomni_exec subtree into the output root first.
    exec_dir = os.path.join(output_dir, ".biomni_exec")
    if os.path.isdir(exec_dir):
        for root, _dirs, files in os.walk(exec_dir):
            for fn in files:
                src = os.path.join(root, fn)
                if not any(src.endswith(pat.lstrip("*")) for pats in buckets.values() for pat in pats):
                    continue
                dst = os.path.join(output_dir, fn)
                try:
                    shutil.move(src, dst)
                except shutil.Error:
                    pass

    for sub, patterns in buckets.items():
        dest = os.path.join(output_dir, sub)
        os.makedirs(dest, exist_ok=True)
        for pat in patterns:
            for f in glob.glob(os.path.join(output_dir, pat)):
                if os.path.basename(f) in keep:
                    continue
                try:
                    shutil.move(f, os.path.join(dest, os.path.basename(f)))
                except shutil.Error:
                    pass


def main() -> int:
    p = argparse.ArgumentParser(description="Run the Biomni agent inside Code Ocean.")
    p.add_argument("--datalake", default="/data/biomni-datalake",
                   help="Path to the mounted Biomni datalake data asset.")
    p.add_argument("--input", default="/data/user-input",
                   help="Path to the mounted input data asset (datasets + optional prompt.txt).")
    p.add_argument("--output", default="/results", help="Results directory.")
    p.add_argument("--prompt", default=None, help="Prompt string.")
    p.add_argument("--prompt-file", default=None, help="Path to a .txt prompt file.")
    p.add_argument("--llm", default=os.getenv("BIOMNI_LLM", DEFAULT_MODEL_ID),
                   help="Model id (see code/biomni_models.py for the catalog).")
    p.add_argument("--source", default=os.getenv("LLM_SOURCE") or None,
                   help="Provider override: Anthropic|OpenAI|AzureOpenAI|Gemini|Bedrock|Groq|Ollama|Custom.")
    p.add_argument("--base-url", default=os.getenv("BIOMNI_CUSTOM_BASE_URL") or None,
                   help="Base URL for a Custom/self-hosted OpenAI-compatible endpoint.")
    p.add_argument("--timeout", type=int, default=int(os.getenv("BIOMNI_TIMEOUT_SECONDS", "1200")),
                   help="Per-code-block execution timeout (seconds).")
    p.add_argument("--no-tool-retriever", action="store_true",
                   help="Disable tool retrieval (puts all tools in context; larger prompt).")
    p.add_argument("--commercial-mode", action="store_true",
                   help="Exclude non-commercial-licensed datasets/tools.")
    args = p.parse_args()

    prompt = resolve_prompt(args)
    # Absolute output path: the agent runs with cwd=output, so later os.path.join
    # calls on args.output must not be relative.
    args.output = os.path.abspath(args.output)
    os.makedirs(args.output, exist_ok=True)
    for sub in ("figures", "tables", "code_generated"):
        os.makedirs(os.path.join(args.output, sub), exist_ok=True)

    # Redirect tempfile.mkdtemp() so Biomni's code executor writes under /results.
    biomni_exec = os.path.join(args.output, ".biomni_exec")
    os.makedirs(biomni_exec, exist_ok=True)
    os.environ["TMPDIR"] = biomni_exec

    cfg = AgentConfig(
        model_id=args.llm,
        source=args.source,
        base_url=args.base_url,
        datalake_asset=args.datalake,
        work_dir=os.path.join(args.output, ".biomni_work"),
        use_tool_retriever=not args.no_tool_retriever,
        timeout_seconds=args.timeout,
        commercial_mode=args.commercial_mode,
    )

    print("=" * 60)
    print(f"Model:    {cfg.model_id}  (source={cfg.source or 'auto'})")
    print(f"Datalake: {cfg.datalake_asset}")
    print(f"Prompt:   {prompt[:300]}{'…' if len(prompt) > 300 else ''}")
    print("=" * 60, flush=True)

    agent, status = build_agent(cfg)
    print(status, flush=True)

    # The agent writes generated files relative to the cwd — point that at /results.
    os.chdir(args.output)

    steps: list[dict] = []
    code_blocks: list[str] = []
    final_answer = ""
    for step in iter_steps(agent, prompt):
        steps.append({"kind": step.kind, "language": step.language, "text": step.text})
        marker = {"reasoning": "🤔", "code": "💻", "observation": "📊",
                  "answer": "✅", "status": "…"}.get(step.kind, "•")
        print(f"\n{marker} [{step.kind}]")
        print(step.text[:2000], flush=True)
        if step.kind == "code":
            code_blocks.append(step.text)
        elif step.kind == "answer":
            final_answer = step.text

    # --- Persist the trajectory --------------------------------------------
    with open(os.path.join(args.output, "steps.jsonl"), "w") as fh:
        for s in steps:
            fh.write(json.dumps(s) + "\n")

    if final_answer:
        Path(os.path.join(args.output, "summary.md")).write_text(
            f"# Biomni analysis summary\n\n**Prompt:** {prompt}\n\n"
            f"**Model:** {cfg.model_id}\n\n---\n\n{final_answer}\n"
        )

    ext = {"python": "py", "bash": "sh", "r": "R"}
    for i, code in enumerate(code_blocks, 1):
        lang = "python"
        for st in steps:
            if st["kind"] == "code" and st["text"] == code:
                lang = st["language"] or "python"
                break
        Path(os.path.join(args.output, "code_generated", f"step_{i:02d}.{ext.get(lang, 'txt')}")).write_text(code)

    # Full conversation history → PDF (and markdown fallback).
    try:
        agent.save_conversation_history(os.path.join(args.output, "trace.pdf"))
    except Exception as e:  # noqa: BLE001
        print(f"Warning: PDF trace failed ({e}); writing markdown trace instead.")
        try:
            md = agent._generate_markdown_content()
            Path(os.path.join(args.output, "trace.md")).write_text(md)
        except Exception as e2:  # noqa: BLE001
            print(f"Warning: markdown trace also failed ({e2}).")

    organize_outputs(args.output)
    print(f"\nDone. {len(steps)} steps, {len(code_blocks)} code blocks. Results in {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
