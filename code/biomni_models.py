"""
Model registry for Biomni-on-Code-Ocean.

Biomni's `get_llm()` (biomni/llm.py) supports these sources:
    OpenAI, AzureOpenAI, Anthropic, Ollama, Gemini, Bedrock, Groq, Custom

This module curates concrete model IDs per source, records which secret /
environment variable each needs, and exposes helpers so the orchestrator and the
Streamlit UI present an identical, governed list of choices. Adding a model here
makes it appear in the Streamlit "Model" selector automatically.

Nothing here calls an LLM — it only describes options and reports which ones are
usable given the secrets currently injected into the capsule.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelOption:
    """One selectable model.

    Attributes:
        id:        The model string passed to Biomni's A1(llm=...).
        label:     Human-friendly name shown in the UI.
        source:    Biomni source provider (drives which langchain backend is used).
        env_keys:  Env vars that must ALL be set for this model to work (AND, not
                   OR). E.g. Azure OpenAI needs both OPENAI_API_KEY and OPENAI_ENDPOINT.
        note:      Short description shown as help text.
        custom:    True if the user must supply a base_url at runtime (Custom source).
    """

    id: str
    label: str
    source: str
    env_keys: tuple[str, ...] = field(default_factory=tuple)
    note: str = ""
    custom: bool = False


# ---------------------------------------------------------------------------
# Curated catalog. Ordered best-default-first within each provider group.
# Model IDs are the strings Biomni hands to the provider SDK verbatim.
# ---------------------------------------------------------------------------
MODELS: list[ModelOption] = [
    # --- Anthropic (recommended default for this capsule) -------------------
    ModelOption("claude-opus-4-8", "Claude Opus 4.8", "Anthropic", ("ANTHROPIC_API_KEY",),
                "Most capable Claude; best for hard multi-step analyses."),
    ModelOption("claude-sonnet-4-6", "Claude Sonnet 4.6", "Anthropic", ("ANTHROPIC_API_KEY",),
                "Strong all-rounder; good speed/quality/cost balance (recommended default)."),
    ModelOption("claude-haiku-4-5-20251001", "Claude Haiku 4.5", "Anthropic", ("ANTHROPIC_API_KEY",),
                "Fastest/cheapest Claude; good for simple tasks and quick iteration."),
    ModelOption("claude-sonnet-4-5", "Claude Sonnet 4.5 (Biomni default)", "Anthropic", ("ANTHROPIC_API_KEY",),
                "Biomni's out-of-the-box default model."),

    # --- OpenAI -------------------------------------------------------------
    ModelOption("gpt-5", "GPT-5", "OpenAI", ("OPENAI_API_KEY",),
                "Uses the Responses API path in Biomni; drops unsupported params automatically."),
    ModelOption("gpt-4.1", "GPT-4.1", "OpenAI", ("OPENAI_API_KEY",),
                "Large-context general model."),
    ModelOption("gpt-4o", "GPT-4o", "OpenAI", ("OPENAI_API_KEY",),
                "Fast multimodal general model."),

    # --- Azure OpenAI (AbbVie internal gateway path) ------------------------
    # Model string must be prefixed with "azure-"; Biomni strips it and uses the
    # value as the Azure *deployment* name. Requires OPENAI_API_KEY + OPENAI_ENDPOINT.
    ModelOption("azure-gpt-4o", "Azure OpenAI: gpt-4o deployment", "AzureOpenAI",
                ("OPENAI_API_KEY", "OPENAI_ENDPOINT"),
                "Routes through an Azure OpenAI deployment — keeps prompts inside the VPC/VNet."),
    ModelOption("azure-gpt-4.1", "Azure OpenAI: gpt-4.1 deployment", "AzureOpenAI",
                ("OPENAI_API_KEY", "OPENAI_ENDPOINT"),
                "Azure deployment name 'gpt-4.1' (rename to match your AbbVie deployment)."),

    # --- Google Gemini (OpenAI-compatible endpoint in Biomni) ---------------
    ModelOption("gemini-2.5-pro", "Gemini 2.5 Pro", "Gemini", ("GEMINI_API_KEY",),
                "Google's flagship; called via the OpenAI-compatible Gemini endpoint."),
    ModelOption("gemini-2.0-flash", "Gemini 2.0 Flash", "Gemini", ("GEMINI_API_KEY",),
                "Fast/cheap Gemini."),

    # --- AWS Bedrock --------------------------------------------------------
    ModelOption("us.anthropic.claude-sonnet-4-5-20250929-v1:0", "Bedrock: Claude Sonnet 4.5", "Bedrock",
                ("AWS_BEARER_TOKEN_BEDROCK", "AWS_ACCESS_KEY_ID"),
                "Claude via AWS Bedrock — useful when the org standardizes on AWS-hosted models."),
    ModelOption("us.meta.llama3-3-70b-instruct-v1:0", "Bedrock: Llama 3.3 70B", "Bedrock",
                ("AWS_BEARER_TOKEN_BEDROCK", "AWS_ACCESS_KEY_ID"),
                "Open-weight Llama via Bedrock."),

    # --- Groq (fast open-weight inference, OpenAI-compatible) ---------------
    ModelOption("llama-3.3-70b-versatile", "Groq: Llama 3.3 70B", "Groq", ("GROQ_API_KEY",),
                "Very fast open-weight inference via Groq."),

    # --- Ollama (fully local / air-gapped) ----------------------------------
    ModelOption("qwen2.5:32b", "Ollama: Qwen2.5 32B (local)", "Ollama", (),
                "Runs against a local Ollama server — no data leaves the capsule. Requires Ollama running."),
    ModelOption("llama3.1:70b", "Ollama: Llama 3.1 70B (local)", "Ollama", (),
                "Local open-weight model via Ollama."),

    # --- Custom OpenAI-compatible endpoint (e.g. SGLang/vLLM, R0 reasoner) ---
    ModelOption("custom", "Custom OpenAI-compatible endpoint", "Custom", (),
                "Any self-hosted OpenAI-compatible server (vLLM, SGLang, internal gateway). "
                "Provide the model name + base URL at runtime.", custom=True),
]

# Default model when nothing is specified. Overridable via BIOMNI_LLM env var.
DEFAULT_MODEL_ID = "claude-sonnet-4-6"

_BY_ID = {m.id: m for m in MODELS}


def get_model(model_id: str) -> ModelOption | None:
    """Return the ModelOption for an id, or None if not in the catalog."""
    return _BY_ID.get(model_id)


def env_keys_present(opt: ModelOption) -> bool:
    """True if every required env-key slot for this model is satisfied.

    Models with no declared env_keys (Ollama, Custom) are always considered
    "present" — their reachability depends on a running server, not a secret.
    """
    for slot in opt.env_keys:
        # A slot may be a single var; treat it as satisfied if set & non-empty.
        if not os.getenv(slot):
            return False
    return True


def available_models(include_unavailable: bool = True) -> list[dict]:
    """Catalog enriched with availability, for the UI.

    Each entry: {option: ModelOption, available: bool, missing: [env vars]}.
    """
    out = []
    for opt in MODELS:
        missing = [k for k in opt.env_keys if not os.getenv(k)]
        avail = (len(missing) == 0)
        if not avail and not include_unavailable:
            continue
        out.append({"option": opt, "available": avail, "missing": missing})
    return out


def resolve_source(model_id: str, explicit_source: str | None = None) -> str | None:
    """Best-effort source for a model id.

    Prefers an explicit source, then the catalog, then None (let Biomni
    auto-detect from the model-name prefix in get_llm()).
    """
    if explicit_source:
        return explicit_source
    opt = _BY_ID.get(model_id)
    return opt.source if opt else None
