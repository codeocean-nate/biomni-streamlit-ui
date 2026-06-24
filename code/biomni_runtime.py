"""
Shared runtime for Biomni-on-Code-Ocean.

Both the headless orchestrator (run_biomni.py) and the interactive Streamlit app
(app.py) build on these helpers so they behave identically:

  * prepare_datalake()  - make Biomni's ~11GB knowledge base usable from a
                          read-only Code Ocean data-asset mount.
  * build_agent()       - construct the A1 agent with a chosen model/provider.
  * iter_steps()        - run a prompt and yield structured, UI-friendly steps
                          (reasoning / code / observation / answer) by parsing
                          Biomni's <execute>/<observation>/<solution> tags.

Importing `biomni` is deferred into the functions so this module can be imported
(and the model registry reused) even in environments where Biomni isn't installed
yet — useful for tests and for the Streamlit UI's degraded/demo mode.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Generator

from biomni_models import DEFAULT_MODEL_ID, get_model, resolve_source

# Tags Biomni's agent uses to delimit code, tool output, and the final answer.
_TAG_RE = {
    "execute": re.compile(r"<execute>(.*?)</execute>", re.DOTALL),
    "observation": re.compile(r"<observation>(.*?)</observation>", re.DOTALL),
    "solution": re.compile(r"<solution>(.*?)</solution>", re.DOTALL),
}


# ---------------------------------------------------------------------------
# Datalake
# ---------------------------------------------------------------------------
def _ensure_symlink(src: str, link: str) -> None:
    """Point `link` at `src`, replacing any stale link. No-op if already correct."""
    if os.path.islink(link):
        if os.path.realpath(link) == os.path.realpath(src):
            return
        os.unlink(link)
    elif os.path.exists(link):
        # A real dir/file is in the way; leave it alone rather than destroy data.
        return
    os.symlink(src, link, target_is_directory=os.path.isdir(src))


def prepare_datalake(asset_path: str | None, work_dir: str) -> tuple[str, list[str] | None, str]:
    """Make a (possibly read-only) datalake usable by A1(path=...).

    Biomni resolves the datalake at ``{path}/biomni_data/data_lake`` and *writes*
    there on first run. Code Ocean data-asset mounts are read-only, so we build a
    writable ``{work_dir}/biomni_data`` and symlink the mounted data into it, then
    tell A1 to skip the S3 download by passing a non-empty ``expected`` list.

    Accepts either layout in the mounted asset:
        <asset>/biomni_data/data_lake/...   (preferred — mirrors A1's own layout)
        <asset>/data_lake/...               (also supported)

    Returns:
        (path_for_A1, expected_data_lake_files_or_None, human_status_message)

    If no pre-built datalake is found, returns (work_dir, None, msg) so A1 will
    download the datalake itself into the writable work_dir.
    """
    os.makedirs(work_dir, exist_ok=True)
    biomni_data = os.path.join(work_dir, "biomni_data")
    os.makedirs(biomni_data, exist_ok=True)

    if not asset_path or not os.path.isdir(asset_path):
        return work_dir, None, (
            f"No datalake mount found; Biomni will download the datalake into "
            f"{work_dir} on first run (~11GB, slow). Attach the datalake data asset "
            f"to skip this."
        )

    # Locate data_lake and benchmark in either supported layout.
    dl_candidates = [
        os.path.join(asset_path, "biomni_data", "data_lake"),
        os.path.join(asset_path, "data_lake"),
    ]
    bm_candidates = [
        os.path.join(asset_path, "biomni_data", "benchmark"),
        os.path.join(asset_path, "benchmark"),
    ]
    src_dl = next((c for c in dl_candidates if os.path.isdir(c)), None)
    src_bm = next((c for c in bm_candidates if os.path.isdir(c)), None)

    if src_dl is None:
        return work_dir, None, (
            f"Datalake mount at {asset_path} has no data_lake/ folder; Biomni will "
            f"download into {work_dir} (~11GB)."
        )

    _ensure_symlink(src_dl, os.path.join(biomni_data, "data_lake"))
    if src_bm is not None:
        _ensure_symlink(src_bm, os.path.join(biomni_data, "benchmark"))

    expected = sorted(os.listdir(src_dl))
    return work_dir, expected, (
        f"Using mounted datalake: {len(expected)} files linked from {src_dl} "
        f"(download skipped)."
    )


# ---------------------------------------------------------------------------
# Agent construction
# ---------------------------------------------------------------------------
@dataclass
class AgentConfig:
    model_id: str = DEFAULT_MODEL_ID
    source: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    datalake_asset: str = "/data/biomni-datalake"
    work_dir: str = "/results/.biomni_work"
    use_tool_retriever: bool = True
    timeout_seconds: int = 1200
    commercial_mode: bool = False


def build_agent(cfg: AgentConfig):
    """Construct and return a Biomni A1 agent plus a status string.

    Raises a clear error if the required API key for the chosen model is absent.
    """
    from biomni.agent import A1  # deferred import

    opt = get_model(cfg.model_id)
    # Validate secrets up front for a friendly error rather than a deep stack trace.
    missing = [k for k in (opt.env_keys if opt else ()) if not os.getenv(k)]
    if missing and cfg.source != "Custom":
        raise RuntimeError(
            f"Model '{cfg.model_id}' needs these secrets, which are not set in this "
            f"capsule: {', '.join(missing)}. Add them as Code Ocean secrets "
            f"(they are injected as environment variables)."
        )

    path_for_agent, expected, status = prepare_datalake(cfg.datalake_asset, cfg.work_dir)
    source = resolve_source(cfg.model_id, cfg.source)

    agent = A1(
        path=path_for_agent,
        llm=cfg.model_id,
        source=source,
        base_url=cfg.base_url,
        api_key=cfg.api_key,
        use_tool_retriever=cfg.use_tool_retriever,
        timeout_seconds=cfg.timeout_seconds,
        commercial_mode=cfg.commercial_mode,
        expected_data_lake_files=expected,  # None -> A1 downloads; list -> skip download
    )

    extra = _load_custom_know_how(agent)
    if extra:
        status += f" Loaded {extra} custom know-how doc(s)."
    return agent, status


def _load_custom_know_how(agent) -> int:
    """Merge this capsule's code/know_how/*.md into the agent's know-how library.

    A1() always builds its KnowHowLoader against the packaged docs, so we load our
    own directory with a second loader and merge — making AbbVie/team docs eligible
    for retrieval. Best-effort: never fail agent construction over know-how.
    """
    know_how_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "know_how")
    if not os.path.isdir(know_how_dir):
        return 0
    try:
        from biomni.know_how.loader import KnowHowLoader
        custom = KnowHowLoader(know_how_dir=know_how_dir)
        if custom.documents and hasattr(agent, "know_how_loader"):
            agent.know_how_loader.documents.update(custom.documents)
            return len(custom.documents)
    except Exception:  # noqa: BLE001
        return 0
    return 0


# ---------------------------------------------------------------------------
# Streaming
# ---------------------------------------------------------------------------
@dataclass
class Step:
    """One structured unit of the agent's trajectory, for display/persistence."""

    kind: str  # 'reasoning' | 'code' | 'observation' | 'answer' | 'status'
    text: str
    language: str = ""  # for kind == 'code'


def _guess_language(code: str) -> str:
    """Heuristic: Biomni wraps shell in `!`/`%%bash` and R in `%%R`/`Rscript`."""
    head = code.lstrip()[:64].lower()
    if head.startswith(("!", "%%bash")) or "Rscript" in code[:80]:
        return "bash"
    if head.startswith("%%r") or re.search(r"library\(|<-|ggplot\(", code[:120]):
        return "r"
    return "python"


def iter_steps(agent, prompt: str, thread_id: int = 42) -> Generator[Step, None, None]:
    """Run `prompt` through the agent, yielding structured Steps as they arrive.

    Mirrors A1.go_stream() but parses the agent's tags so callers get clean
    reasoning / code / observation / answer blocks instead of one pretty-printed
    blob. Also sets agent._conversation_state so save_conversation_history() works
    afterwards (identical to go()/go_stream()).
    """
    from langchain_core.messages import HumanMessage  # deferred import

    # Tool retrieval (same as go_stream); non-fatal if it fails.
    if getattr(agent, "use_tool_retriever", False):
        yield Step("status", "Retrieving relevant tools, datasets, and libraries…")
        try:
            selected = agent._prepare_resources_for_retrieval(prompt)
            if selected:
                agent.update_system_prompt_with_selected_resources(selected)
        except Exception as e:  # noqa: BLE001
            yield Step("status", f"Tool retrieval unavailable ({e}); using all tools.")

    inputs = {"messages": [HumanMessage(content=prompt)], "next_step": None}
    config = {"recursion_limit": 500, "configurable": {"thread_id": thread_id}}
    agent.log = []
    final_state = None
    seen: set[str] = set()

    for s in agent.app.stream(inputs, stream_mode="values", config=config):
        final_state = s
        if not s.get("messages"):
            continue
        message = s["messages"][-1]
        content = message.content if isinstance(message.content, str) else str(message.content)
        if not content or content == prompt:
            continue
        key = content[:200]
        if key in seen:
            continue
        seen.add(key)
        agent.log.append(content)

        # Reasoning = text before the first tag.
        positions = [m.start() for m in (_TAG_RE[t].search(content) for t in _TAG_RE) if m]
        if positions:
            thinking = content[: min(positions)].strip()
            if thinking:
                yield Step("reasoning", thinking)
        elif not any(t in content for t in ("<execute>", "<observation>", "<solution>")):
            # A plain assistant message with no tags — show it as reasoning.
            yield Step("reasoning", content.strip())

        for m in _TAG_RE["execute"].finditer(content):
            code = m.group(1).strip()
            if code:
                yield Step("code", code, language=_guess_language(code))
        for m in _TAG_RE["observation"].finditer(content):
            obs = m.group(1).strip()
            if obs:
                yield Step("observation", obs)
        for m in _TAG_RE["solution"].finditer(content):
            sol = m.group(1).strip()
            if sol:
                yield Step("answer", sol)

    agent._conversation_state = final_state
