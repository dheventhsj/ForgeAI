"""ForgeAI review workspace. The UI calls the same shared factory/runtime services as the API."""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path

import streamlit as st

from forgeai.ingestion import MAX_CORPUS_BYTES, MAX_FILE_BYTES, SUPPORTED, chunk_documents, ingest
from forgeai.intake import analyze_groundability, build_requirements
from forgeai.orchestrator import run_factory
from forgeai.providers import provider_profile
from forgeai.runtime import AgentRuntime
from forgeai.schemas import PipelineRequest

st.set_page_config(page_title="ForgeAI | Agent Engineering", page_icon="⚒️", layout="wide")
st.markdown(
    """
    <style>
    :root { --ink: #e9eefc; --muted: #9ca9c7; --line: #253252; --panel: #111b31; --accent: #7c8cff; }
    .stApp { background: radial-gradient(circle at 15% 0%, #172747 0, #0b1120 40%, #080d18 100%); color: var(--ink); }
    [data-testid="stSidebar"] { background: #0b1324; border-right: 1px solid var(--line); }
    h1, h2, h3 { letter-spacing: -.025em; }
    .hero { padding: 1.1rem 1.3rem; border: 1px solid #33446d; border-radius: 16px; background: linear-gradient(120deg, #172747, #111a30); margin-bottom: 1rem; }
    .hero p, .muted { color: var(--muted); }
    div[data-testid="stMetric"] { background: #111b31; border: 1px solid var(--line); border-radius: 12px; padding: .8rem 1rem; }
    div[data-testid="stMetricValue"] { color: #dbe4ff; }
    .stButton button[kind="primary"] { background: #6879f6; border-color: #6879f6; }
    </style>
    """,
    unsafe_allow_html=True,
)

APP_ROOT = Path(os.getenv("FORGEAI_SESSION_ROOT", tempfile.gettempdir())).resolve() / "forgeai-sessions"
MAX_UPLOAD_FILES = 100
SUPPORTED_UPLOADS = sorted(suffix.lstrip(".") for suffix in SUPPORTED)


def _workspace() -> Path:
    if "workspace_id" not in st.session_state:
        st.session_state.workspace_id = uuid.uuid4().hex
    path = APP_ROOT / st.session_state.workspace_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _runs() -> list[dict]:
    root = _workspace() / "runs"
    result = []
    if not root.is_dir():
        return result
    for report_path in sorted(root.glob("*/quality_report.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            result.append({"run_id": report_path.parent.name, "path": report_path.parent, "report": report})
        except (OSError, json.JSONDecodeError):
            continue
    return result


def _save_uploads(files, target: Path) -> list[str]:
    if not files:
        raise ValueError("Upload at least one knowledge document.")
    if len(files) > MAX_UPLOAD_FILES:
        raise ValueError(f"Upload no more than {MAX_UPLOAD_FILES} files per run.")
    target.mkdir(parents=True, exist_ok=True)
    total = 0
    seen = set()
    saved = []
    for upload in files:
        original = upload.name
        name = Path(original).name
        suffix = Path(name).suffix.lower()
        if name != original or "\x00" in name or suffix not in SUPPORTED:
            raise ValueError(f"Unsupported or unsafe filename: {original}")
        if name.casefold() in seen:
            raise ValueError(f"Duplicate filename: {name}")
        seen.add(name.casefold())
        content = upload.getvalue()
        if len(content) > MAX_FILE_BYTES:
            raise ValueError(f"{name} exceeds the 20 MiB per-file limit.")
        total += len(content)
        if total > MAX_CORPUS_BYTES:
            raise ValueError("The uploaded corpus exceeds the 100 MiB total limit.")
        (target / name).write_bytes(content)
        saved.append(name)
    return saved


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _report_table(runs: list[dict]) -> list[dict]:
    return [
        {
            "Run": item["run_id"],
            "Agent": item["report"].get("agent_name", item["run_id"]),
            "Status": item["report"].get("quality_status", "complete"),
            "Score": item["report"].get("final_scorecard", {}).get("score", 0),
            "Cases": item["report"].get("final_scorecard", {}).get("case_count", 0),
            "Provider": item["report"].get("model_execution", {}).get("provider", "unknown"),
        }
        for item in runs
    ]


provider = provider_profile()
runs = _runs()
st.sidebar.markdown("## ForgeAI")
st.sidebar.caption("The Agent That Builds Agents")
st.sidebar.markdown(f"**Runtime**  \n`{provider['provider']}`")
st.sidebar.caption("No external model is required. Local Ollama is optional and off by default.")
st.sidebar.divider()
st.sidebar.caption("Upload limits: 20 MiB per file · 100 MiB per corpus · 100 files")
st.sidebar.caption("Runs are isolated to this browser session and stored in a temporary folder on the app host. Avoid sensitive documents.")

st.markdown(
    "<div class='hero'><h1>ForgeAI</h1><p>Design, test, improve, and export source-grounded agents with evidence from every run.</p></div>",
    unsafe_allow_html=True,
)
overview_tab, create_tab, evaluation_tab, playground_tab, registry_tab = st.tabs(
    ["Overview", "Create agent", "Evaluation lab", "Agent playground", "Agent registry & exports"]
)

with overview_tab:
    scores = [item["report"].get("final_scorecard", {}).get("score", 0) for item in runs]
    average = sum(scores) / len(scores) if scores else 0.0
    generated = sum((item["path"] / "agent_definition.json").is_file() for item in runs)
    a, b, c, d = st.columns(4)
    a.metric("Factory runs", len(runs))
    b.metric("Agents generated", generated)
    c.metric("Average measured score", f"{average:.0%}" if runs else "—")
    d.metric("Current evaluation mode", "Deterministic" if provider["provider"] != "ollama" else "Local Ollama")
    st.subheader("Recent executions")
    if runs:
        st.dataframe(_report_table(runs[:10]), width="stretch", hide_index=True)
        if scores:
            st.bar_chart({"Measured score": scores})
    else:
        st.info("No runs in this browser session yet. Start with a brief and a small folder of knowledge files.")
    st.caption("A high deterministic score means the configured checks passed; it is not a semantic-accuracy guarantee.")

with create_tab:
    st.subheader("Build a new agent")
    st.write("Describe the assistant, upload its approved sources, inspect the requirements, then run the factory.")
    with st.form("inspect_request", clear_on_submit=False):
        brief = st.text_area("One-paragraph brief", height=120, placeholder="Build an assistant that helps...")
        uploads = st.file_uploader("Knowledge documents", type=SUPPORTED_UPLOADS, accept_multiple_files=True)
        mode_col, budget_col = st.columns(2)
        unattended = mode_col.checkbox("Run unattended", value=True, help="Use conservative defaults and record assumptions without pausing for answers.")
        max_iterations = budget_col.slider("Maximum optimization iterations", min_value=0, max_value=3, value=3)
        model_choice = st.selectbox("Response engine", ["Deterministic evidence runtime", "Local Ollama model"], help="The deterministic runtime is reproducible and works in hosted deployments. Ollama requires a local Ollama service on the same host.")
        inspect = st.form_submit_button("Inspect brief and documents", type="primary")
    if inspect:
        try:
            if len(brief.strip()) < 10:
                raise ValueError("Write a brief of at least 10 characters.")
            work = _workspace() / "drafts" / uuid.uuid4().hex
            names = _save_uploads(uploads, work / "documents")
            docs = ingest(work / "documents")
            if not docs:
                raise ValueError("No supported content was found in the uploaded files.")
            chunks = chunk_documents(docs)
            req = build_requirements(brief, docs, unattended=unattended)
            ground = analyze_groundability(req, docs, chunks)
            st.session_state.draft = {
                "brief": brief.strip(), "documents_path": str(work / "documents"),
                "unattended": unattended, "max_iterations": max_iterations,
                "model_provider": "ollama" if model_choice == "Local Ollama model" else "deterministic",
                "files": names, "requirements": req.model_dump(), "groundability": ground.model_dump(),
            }
            st.success(f"Inspected {len(docs)} source records from {len(names)} files.")
        except (OSError, ValueError) as exc:
            st.error(str(exc))

    draft = st.session_state.get("draft")
    if draft:
        st.divider()
        st.subheader("Requirements review")
        col_req, col_ground = st.columns(2)
        with col_req:
            st.markdown("**Structured requirements**")
            st.json(draft["requirements"])
            st.caption("Sources: " + ", ".join(draft["files"]))
        with col_ground:
            st.markdown("**Groundability**")
            st.json(draft["groundability"])
        answers = {}
        questions = draft["requirements"].get("clarification_questions", [])
        if questions and not draft["unattended"]:
            st.markdown("**Clarification questions**")
            for i, question in enumerate(questions[:5]):
                value = st.text_input(question, key=f"clarification_{i}_{st.session_state.workspace_id}")
                if value.strip():
                    answers[question] = value.strip()
        approved = st.checkbox("I reviewed this requirements draft and want to build the agent.", value=False, key="approve_requirements")
        if st.button("Build and evaluate", type="primary", disabled=not approved):
            request = PipelineRequest(
                brief=draft["brief"], documents_path=draft["documents_path"],
                unattended=draft["unattended"], clarification_answers=answers,
                max_iterations=draft["max_iterations"], model_provider=draft["model_provider"],
            )
            try:
                with st.spinner("Running the real factory pipeline…"):
                    result = run_factory(request, output_root=_workspace() / "runs", db_path=_workspace() / "forgeai.sqlite3")
                st.session_state.active_run_id = result["run_id"]
                st.success(f"Run {result['run_id']} completed · {result['report']['quality_status']}")
                st.json(result["report"])
                report_path = Path(result["output_dir"]) / "quality_report.md"
                if report_path.is_file():
                    st.download_button("Download quality report", report_path.read_bytes(), file_name="quality_report.md", mime="text/markdown")
                bundle_path = Path(result["bundle"])
                st.download_button("Download runnable agent bundle", bundle_path.read_bytes(), file_name=f"forgeai-{result['run_id']}-agent.zip", mime="application/zip")
                st.caption("The run completed synchronously; stage records below are actual persisted events, not simulated progress.")
                st.json(_read_json(Path(result["output_dir"]) / "stage_log.json"))
            except Exception as exc:  # noqa: BLE001 - surfaced to the requester; the run also writes an error artifact when possible
                st.error(f"Factory execution failed: {type(exc).__name__}: {str(exc)[:300]}")

with evaluation_tab:
    st.subheader("Evaluation lab")
    if not runs:
        st.info("Build an agent first to inspect its generated cases and scored responses.")
    else:
        labels = [f"{item['run_id']} · {item['report'].get('quality_status', 'complete')}" for item in runs]
        index = st.selectbox("Select a run", range(len(runs)), format_func=lambda i: labels[i], key="evaluation_run")
        run = runs[index]
        eval_file = run["path"] / "evaluation_transcript.json"
        if eval_file.is_file():
            records = _read_json(eval_file)
            score = run["report"].get("final_scorecard", {})
            m1, m2, m3 = st.columns(3)
            m1.metric("Passed", score.get("passed", 0))
            m2.metric("Failed", score.get("failed", 0))
            m3.metric("Case count", score.get("case_count", len(records)))
            st.dataframe(
                [{"Case": row["test_case_id"], "Category": row["category"], "Question": row["question"], "Passed": row["score"]["passed"], "Failure": row["score"].get("failure_category"), "Answer": row["response"]["answer"], "Citations": ", ".join(row["response"]["citations"])} for row in records],
                width="stretch", hide_index=True,
            )
            with st.expander("View case evidence and judge notes"):
                case_id = st.selectbox("Case", [row["test_case_id"] for row in records], key=f"eval_case_{run['run_id']}")
                st.json(next(row for row in records if row["test_case_id"] == case_id))
        else:
            st.warning("This older run predates per-case response transcripts.")

with playground_tab:
    st.subheader("Agent playground")
    if not runs:
        st.info("Build an agent first to try the generic chat runtime.")
    else:
        labels = [f"{item['run_id']} · {item['path'].name}" for item in runs]
        index = st.selectbox("Agent", range(len(runs)), format_func=lambda i: labels[i], key="playground_run")
        run = runs[index]
        question = st.text_input("Ask this agent", key=f"chat_question_{run['run_id']}")
        if st.button("Ask agent", type="primary", disabled=not question.strip()):
            try:
                knowledge = run["path"] / "knowledge"
                chunks = chunk_documents(ingest(knowledge))
                runtime = AgentRuntime.load(run["path"] / "agent_definition.json", chunks, knowledge)
                response = runtime.ask(question.strip())
                st.markdown(f"**{response.status.title()}**")
                st.write(response.answer)
                if response.citations:
                    st.caption("Sources: " + ", ".join(response.citations))
                if response.tool_usage:
                    st.caption("Tools: " + ", ".join(f"{tool['name']} ({tool['status']})" for tool in response.tool_usage))
                for limitation in response.limitations:
                    st.warning(limitation)
            except (OSError, ValueError, KeyError) as exc:
                st.error(f"The agent could not answer safely: {exc}")

with registry_tab:
    st.subheader("Agent registry and run artifacts")
    if not runs:
        st.info("Generated agents will appear here for this browser session.")
    else:
        for run in runs:
            report = run["report"]
            with st.expander(f"{report.get('agent_name', run['run_id'])} · {run['run_id']} · {report.get('quality_status', 'complete')}"):
                st.write(report.get("requested_capabilities", []))
                st.caption(f"Score: {report.get('final_scorecard', {}).get('score', 0):.0%} · {report.get('execution_duration_seconds', 0):.2f}s")
                files = sorted(path for path in run["path"].iterdir() if path.is_file())
                selected = st.selectbox("Artifact", files, format_func=lambda path: path.name, key=f"artifact_{run['run_id']}")
                if selected.is_file():
                    mime = "application/zip" if selected.suffix == ".zip" else "application/json" if selected.suffix == ".json" else "text/markdown"
                    st.download_button("Download selected artifact", selected.read_bytes(), file_name=selected.name, mime=mime, key=f"download_{run['run_id']}")
                with st.expander("Quality report"):
                    st.json(report)
