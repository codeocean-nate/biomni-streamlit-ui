"""
Research Agent — Streamlit UI for the Biomni A1 agent on Code Ocean.

Clean modern layout: dark sidebar for controls, main chat area, collapsible
results drawer. Deliberately agnostic styling — no Biomni/Filo visual chrome.

Run:
    streamlit run streamlit_app.py
    BIOMNI_DEMO_MODE=1 streamlit run streamlit_app.py   # UI-only demo
"""

from __future__ import annotations

import mimetypes
import os
import re
import shutil
import time
from pathlib import Path

import streamlit as st

from biomni_models import DEFAULT_MODEL_ID, available_models, get_model
from biomni_runtime import AgentConfig, Step

# ── page + palette ──────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Research Agent",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Palette
BG       = "#F8FAFC"   # main bg (slate-50)
SIDEBAR  = "#0F172A"   # dark navy
S_TEXT   = "#CBD5E1"   # sidebar text
S_MUTED  = "#64748B"   # sidebar muted
BLUE     = "#3B82F6"   # accent blue
BLUE_LT  = "#EFF6FF"   # user bubble bg
BORDER   = "#E2E8F0"
INK      = "#0F172A"
MUTED    = "#64748B"
SUCCESS  = "#10B981"

st.markdown(f"""
<style>
  /* ── global ── */
  #MainMenu, header[data-testid="stHeader"], footer {{ display:none; }}
  .stApp {{ background:{BG}; color:{INK}; }}
  html, body, [class*="css"] {{
    font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif;
  }}
  .block-container {{ padding: 0.5rem 1.5rem 1rem; max-width: 100%; }}

  /* ── sidebar ── */
  [data-testid="stSidebar"] {{ background:{SIDEBAR} !important; }}
  [data-testid="stSidebar"] * {{ color:{S_TEXT} !important; }}
  [data-testid="stSidebar"] .stSelectbox label,
  [data-testid="stSidebar"] .stSlider label,
  [data-testid="stSidebar"] p {{ color:{S_MUTED} !important; font-size:12px; }}
  [data-testid="stSidebar"] .stButton>button {{
    background: rgba(59,130,246,0.15); border: 1px solid rgba(59,130,246,0.4);
    color:{S_TEXT} !important; border-radius:6px; width:100%;
  }}
  [data-testid="stSidebar"] .stButton>button:hover {{
    background: rgba(59,130,246,0.3);
  }}
  [data-testid="stSidebar"] [data-testid="stSelectbox"] > div > div {{
    background: rgba(255,255,255,0.07); border-color: rgba(255,255,255,0.15);
    color:{S_TEXT} !important;
  }}

  /* ── chat messages ── */
  [data-testid="stChatMessage"] {{ background: transparent; padding: 0; }}
  [data-testid="stChatMessage"][aria-label="user"] .stChatMessageContent {{
    background: {BLUE_LT}; border: 1px solid {BORDER};
    border-radius: 12px; padding: 10px 14px;
  }}
  [data-testid="stChatMessage"][aria-label="assistant"] .stChatMessageContent {{
    background: #fff; border: 1px solid {BORDER};
    border-radius: 12px; padding: 10px 14px;
  }}
  [data-testid="stChatMessage"] p,
  [data-testid="stChatMessage"] li,
  [data-testid="stChatMessageContent"] {{ color:{INK} !important; }}

  /* ── status box ── */
  [data-testid="stStatus"] {{ border-radius: 8px; }}

  /* ── forms + inputs ── */
  .stTextArea textarea {{
    background: #fff; border-radius: 8px;
    border: 1px solid {BORDER}; font-size: 14px;
  }}
  .stFormSubmitButton>button {{
    background: {BLUE}; color: #fff; border: none;
    border-radius: 8px; font-weight: 600; padding: 0.4rem 1.2rem;
  }}
  .stFormSubmitButton>button:hover {{ background: #2563EB; color:#fff; }}
  .stButton>button {{
    text-align: left; background: transparent; border: none;
    border-bottom: 1px solid {BORDER}; border-radius: 0;
    color: {BLUE}; font-size: 13px; padding: 8px 4px; width: 100%;
  }}
  .stButton>button:hover {{ background: {BLUE_LT}; }}

  /* ── results drawer ── */
  .ra-results-header {{
    font-size: 11px; font-weight: 700; letter-spacing: 1px;
    text-transform: uppercase; color: {MUTED}; margin-bottom: 8px;
  }}
  [data-testid="stDownloadButton"]>button {{
    font-size: 11px; padding: 2px 8px; min-height: 0; width: auto;
    line-height: 1.4; border: 1px solid {BORDER}; border-radius: 6px;
    background: #fff; color: {INK}; font-weight: 500;
  }}
  [data-testid="stDownloadButton"]>button:hover {{
    background: {BLUE_LT}; border-color: #BFDBFE;
  }}
  [data-testid="stDownloadButton"] {{ margin-bottom: 2px; }}

  /* ── misc ── */
  .ra-badge {{
    display: inline-block; font-size: 11px; padding: 2px 9px;
    border-radius: 999px; font-weight: 500;
  }}
  .ra-badge.live {{ background:#D1FAE5; color:#065F46; border:1px solid #6EE7B7; }}
  .ra-badge.demo {{ background:#FEF9C3; color:#854D0E; border:1px solid #FDE047; }}
  .ra-step-code pre {{ font-size: 12px; }}
</style>
""", unsafe_allow_html=True)

# ── paths ────────────────────────────────────────────────────────────────────

RESULTS_DIR = os.path.abspath(
    os.getenv("BIOMNI_RESULTS_DIR", "/results" if os.path.isdir("/results") else "./app_results")
)
_EXEC_DIR = os.path.join(RESULTS_DIR, ".biomni_exec")
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(_EXEC_DIR, exist_ok=True)
os.environ["TMPDIR"] = _EXEC_DIR

_OUTPUT_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".svg",
                ".csv", ".tsv", ".xlsx", ".parquet", ".html", ".json"}

# ── helpers ──────────────────────────────────────────────────────────────────

def biomni_importable() -> bool:
    try:
        import biomni  # noqa: F401
        return True
    except Exception:
        return False


def is_demo(model_id: str) -> bool:
    if os.getenv("BIOMNI_DEMO_MODE") == "1":
        return True
    if not biomni_importable():
        return True
    opt = get_model(model_id)
    if opt and opt.custom and not st.session_state.get("base_url"):
        return True
    if opt and opt.env_keys and any(not os.getenv(k) for k in opt.env_keys):
        return True
    return False


@st.cache_resource(show_spinner=False)
def get_agent(model_id: str, source: str | None, base_url: str | None, timeout: int):
    from biomni_runtime import build_agent
    cfg = AgentConfig(
        model_id=model_id, source=source, base_url=base_url,
        work_dir=os.path.join(RESULTS_DIR, ".biomni_work"), timeout_seconds=timeout,
    )
    return build_agent(cfg)


def demo_steps(prompt: str):
    yield Step("status", "Demo mode — simulating agent run (no LLM call).")
    time.sleep(0.3)
    yield Step("reasoning", "Outlining the analysis plan: ingest data, run the requested method, produce output figures.")
    time.sleep(0.3)
    yield Step("code",
               "import scanpy as sc\nadata = sc.read_h5ad('/data/user-input/sample.h5ad')\n"
               "sc.pp.normalize_total(adata)\nsc.pp.log1p(adata)\n"
               "sc.tl.rank_genes_groups(adata, 'condition', method='wilcoxon')",
               language="python")
    time.sleep(0.3)
    yield Step("observation", "Differential genes computed: top markers CD3D, MS4A1, LYZ, NKG7.")
    time.sleep(0.2)
    yield Step("answer",
               f"**Demo result.** In a live run the agent would execute the code above and return "
               f"figures and tables.\n\n> {prompt}\n\n"
               f"Add an `ANTHROPIC_API_KEY` secret and attach the datalake data asset to run for real.")


def run_agent(prompt: str, model_id: str, source: str | None, base_url: str | None, timeout: int):
    agent, status = get_agent(model_id, source, base_url, timeout)
    from biomni_runtime import iter_steps
    yield Step("status", status)
    yield from iter_steps(agent, prompt)


def _collect_from_tmp(since: float) -> int:
    _out_exts = {".png", ".jpg", ".jpeg", ".pdf", ".svg", ".csv", ".tsv", ".xlsx", ".parquet", ".html"}
    count = 0
    for scan_root in ["/tmp", _EXEC_DIR]:
        if not os.path.isdir(scan_root):
            continue
        for root, dirs, files in os.walk(scan_root):
            try:
                if os.path.getmtime(root) < since - 10:
                    dirs.clear()
                    continue
            except OSError:
                dirs.clear()
                continue
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for fn in files:
                if fn.startswith("."):
                    continue
                src = os.path.join(root, fn)
                if Path(src).suffix.lower() not in _out_exts:
                    continue
                try:
                    if os.path.getmtime(src) < since - 10:
                        continue
                    dst = os.path.join(RESULTS_DIR, fn)
                    if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src):
                        continue
                    stem, sfx = Path(fn).stem, Path(fn).suffix
                    i = 1
                    while os.path.exists(dst):
                        dst = os.path.join(RESULTS_DIR, f"{stem}_{i}{sfx}")
                        i += 1
                    shutil.copy2(src, dst)
                    count += 1
                except OSError:
                    continue
    return count


def _result_files() -> list[tuple[str, str]]:
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for base in ("figures", "tables", "code_generated", ""):
        d = os.path.join(RESULTS_DIR, base) if base else RESULTS_DIR
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.startswith("."):
                continue
            absp = os.path.join(d, fn)
            if not os.path.isfile(absp):
                continue
            real = os.path.realpath(absp)
            if real in seen:
                continue
            seen.add(real)
            out.append((os.path.join(base, fn) if base else fn, absp))
    if os.path.isdir(_EXEC_DIR):
        for root, dirs, files in os.walk(_EXEC_DIR):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for fn in sorted(files):
                absp = os.path.join(root, fn)
                if Path(absp).suffix.lower() not in _OUTPUT_EXTS:
                    continue
                real = os.path.realpath(absp)
                if real in seen:
                    continue
                seen.add(real)
                out.append((os.path.relpath(absp, RESULTS_DIR), absp))
    return out


def render_step(step) -> None:
    kind = getattr(step, "kind", step.get("kind") if isinstance(step, dict) else "")
    text = getattr(step, "text", step.get("text") if isinstance(step, dict) else "")
    language = getattr(step, "language", "") if not isinstance(step, dict) else step.get("language", "")
    if kind == "status":
        st.caption(f"↳ {text}")
    elif kind == "reasoning":
        st.markdown(f"**Reasoning** — {text}")
    elif kind == "code":
        st.code(text, language=language or "python")
    elif kind == "observation":
        st.code(text, language="text")
    elif kind == "answer":
        st.markdown(text)
    else:
        st.markdown(text)


# ── session state ─────────────────────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = [{
        "role": "assistant",
        "answer": (
            "Hi — I'm an AI research agent that plans and executes bioinformatics analyses. "
            "Describe your task and I'll write and run the code, generate figures, and summarize results.\n\n"
            "**I can help with:**\n"
            "- Differential expression, scRNA-seq, multi-omics\n"
            "- Target discovery, pathway enrichment, survival analysis\n"
            "- Literature search, clinical trial mapping, DepMap queries\n"
            "- Alignment, variant calling, assembly (STAR, Strelka2, SPAdes…)\n\n"
            "What would you like to analyze?"
        ),
        "steps": [],
        "followups": [
            "Run differential expression on scRNA-seq data with Seurat or Scanpy",
            "Perform GSEA pathway enrichment on a gene list",
            "Map my target against Open Targets disease associations",
            "Design a power analysis for an upcoming experiment",
        ],
    }]
if "pending" not in st.session_state:
    st.session_state.pending = None


def submit(prompt: str):
    prompt = (prompt or "").strip()
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.session_state.pending = prompt


# ── sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown(
        "<div style='font-size:18px;font-weight:700;color:#F1F5F9;margin-bottom:4px;'>"
        "Research Agent</div>"
        "<div style='font-size:11px;color:#475569;margin-bottom:24px;'>Powered by Biomni A1</div>",
        unsafe_allow_html=True,
    )

    # Model selector
    st.markdown("<div style='font-size:11px;font-weight:600;color:#475569;letter-spacing:.8px;text-transform:uppercase;margin-bottom:6px;'>Model</div>", unsafe_allow_html=True)
    opts = available_models(include_unavailable=True)
    labels, ids = [], []
    for entry in opts:
        o = entry["option"]
        lock = "" if entry["available"] else " 🔒"
        labels.append(f"{o.label}{lock}")
        ids.append(o.id)
    env_default = os.getenv("BIOMNI_LLM", DEFAULT_MODEL_ID)
    current = st.session_state.get("model_id", env_default)
    default_idx = ids.index(current) if current in ids else (ids.index(env_default) if env_default in ids else 0)
    choice = st.selectbox("model", labels, index=default_idx, label_visibility="collapsed")
    st.session_state.model_id = ids[labels.index(choice)]

    if st.session_state.model_id == "custom":
        st.text_input("Model name", key="custom_model_name", placeholder="e.g. qwen2.5-72b")
        st.text_input("Base URL", key="base_url", placeholder="http://host:8000/v1")

    st.divider()

    # Timeout
    st.markdown("<div style='font-size:11px;font-weight:600;color:#475569;letter-spacing:.8px;text-transform:uppercase;margin-bottom:6px;'>Timeout (seconds)</div>", unsafe_allow_html=True)
    st.session_state.timeout = st.slider("timeout", 120, 3600, st.session_state.get("timeout", 1200), step=60, label_visibility="collapsed")

    st.divider()

    # Mode badge
    demo_now = is_demo(st.session_state.model_id)
    badge_cls = "demo" if demo_now else "live"
    badge_lbl = "Demo mode" if demo_now else "Live agent"
    st.markdown(f'<span class="ra-badge {badge_cls}">{badge_lbl}</span>', unsafe_allow_html=True)

    st.divider()

    # New session
    if st.button("New session", use_container_width=True):
        for k in ["messages", "pending", "todos"]:
            st.session_state.pop(k, None)
        st.rerun()

# ── main layout: chat | results ───────────────────────────────────────────────

chat_col, results_col = st.columns([3, 1], gap="large")

# ── RESULTS panel ─────────────────────────────────────────────────────────────
with results_col:
    st.markdown('<div class="ra-results-header">Results</div>', unsafe_allow_html=True)
    files = _result_files()
    if not files:
        st.caption("Files appear here after a run.")
    else:
        for relpath, absp in files[:40]:
            ext = Path(absp).suffix.lower()
            try:
                raw = Path(absp).read_bytes()
            except OSError:
                continue
            if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
                st.image(absp, use_container_width=True)
            mime = mimetypes.guess_type(absp)[0] or "application/octet-stream"
            st.download_button(
                label=f"⬇ {os.path.basename(relpath)}",
                data=raw,
                file_name=os.path.basename(relpath),
                mime=mime,
                key=f"dl_{relpath}",
            )

# ── CHAT panel ────────────────────────────────────────────────────────────────
with chat_col:
    # Render history
    for i, msg in enumerate(st.session_state.messages):
        if msg["role"] == "user":
            with st.chat_message("user"):
                st.markdown(msg["content"])
        else:
            with st.chat_message("assistant"):
                if msg.get("steps"):
                    with st.expander(f"Agent trace ({len(msg['steps'])} steps)", expanded=False):
                        for s in msg["steps"]:
                            render_step(s)
                if msg.get("answer"):
                    st.markdown(msg["answer"])
                for j, fu in enumerate(msg.get("followups") or []):
                    st.button(f"↳ {fu}", key=f"fu_{i}_{j}", on_click=submit, args=(fu,))

    # Run pending prompt
    if st.session_state.pending:
        prompt = st.session_state.pending
        st.session_state.pending = None
        sel = st.session_state.model_id
        demo = is_demo(sel)
        os.makedirs(RESULTS_DIR, exist_ok=True)
        prev_cwd = os.getcwd()
        run_start = time.time()

        if sel == "custom":
            real_model = st.session_state.get("custom_model_name") or "custom"
            src, burl = "Custom", st.session_state.get("base_url")
        else:
            real_model, src, burl = sel, None, None
        run_timeout = st.session_state.get("timeout", 1200)

        collected: list[dict] = []
        answer_text = ""
        try:
            try:
                os.chdir(RESULTS_DIR)
            except Exception:
                pass
            with st.chat_message("assistant"):
                status_box = st.status(
                    "Running analysis…" + ("  (demo)" if demo else ""),
                    expanded=True,
                )
                try:
                    gen = demo_steps(prompt) if demo else run_agent(prompt, real_model, src, burl, run_timeout)
                    for step in gen:
                        with status_box:
                            render_step(step)
                        if step.kind == "answer":
                            answer_text = step.text
                        if step.kind != "status":
                            collected.append({"kind": step.kind, "text": step.text, "language": step.language})
                    status_box.update(label="Complete", state="complete", expanded=False)
                except Exception as e:
                    status_box.update(label="Error", state="error")
                    answer_text = f"Run failed: `{e}`"
                    st.error(answer_text)
        finally:
            _collect_from_tmp(run_start)
            os.chdir(prev_cwd)

        st.session_state.messages.append({
            "role": "assistant", "steps": collected,
            "answer": answer_text, "followups": [],
        })
        st.rerun()

    # Input composer
    with st.form("composer", clear_on_submit=True):
        text = st.text_area(
            "message", placeholder="Describe your analysis…",
            label_visibility="collapsed", height=80,
        )
        sent = st.form_submit_button("Send →", use_container_width=False)
        if sent:
            submit(text)
            st.rerun()
