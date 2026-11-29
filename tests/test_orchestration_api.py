import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from forgeai.api import app
from forgeai.orchestrator import TRANSITIONS, run_factory
from forgeai.persistence import RunStore
from forgeai.runtime import AgentRuntime
from forgeai.schemas import PipelineRequest


def make_corpus(path: Path):
    path.mkdir(parents=True)
    (path / "guide.md").write_text("Visitors must remain with their assigned host inside a controlled work area. Questions about site access go to the duty supervisor. The supervisor records access exceptions in the site log.", encoding="utf-8")


def test_pipeline_writes_valid_artifacts_and_persists_states(tmp_path: Path):
    docs = tmp_path / "docs"
    make_corpus(docs)
    out = tmp_path / "runs"
    result = run_factory(PipelineRequest(brief="Build a visitor access assistant for site staff", documents_path=str(docs), max_iterations=3, run_id="unseen"), out, tmp_path / "runs.sqlite3")
    output = Path(result["output_dir"])
    cases = json.loads((output / "evaluation_set.json").read_text(encoding="utf-8"))
    assert len(cases) >= 20
    assert (output / "quality_report.json").exists()
    assert (output / "quality_report.md").exists()
    assert (output / "input_brief.md").read_text(encoding="utf-8").startswith("Build a visitor")
    transcript = json.loads((output / "evaluation_transcript.json").read_text(encoding="utf-8"))
    assert len(transcript) == len(cases)
    assert all("response" in row and "deterministic_checks" in row["score"] for row in transcript)
    iteration_log = json.loads((output / "iteration_log.json").read_text(encoding="utf-8"))
    assert len(iteration_log) <= 3
    assert (output / "agent_bundle.zip").is_file()
    events = RunStore(tmp_path / "runs.sqlite3").events("unseen")
    assert events[-1]["state"] == "complete"


def test_transition_graph_caps_optimizer_at_three():
    assert "optimization" in TRANSITIONS["evaluation"]
    request = PipelineRequest(brief="Build a source grounded assistant", documents_path="x", max_iterations=3)
    assert request.max_iterations == 3
    with pytest.raises(ValidationError):
        PipelineRequest(brief="Build a source grounded assistant", documents_path="x", max_iterations=4)


def test_api_health_and_rejects_outside_document_root(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FORGEAI_DOCUMENT_ROOT", str(tmp_path))
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    response = client.post("/runs", json={"brief": "Build an assistant for visitors", "documents_path": str(Path("C:/")), "max_iterations": 0})
    assert response.status_code in (400, 422)


def test_api_uploads_are_bounded_and_server_named(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FORGEAI_DOCUMENT_ROOT", str(tmp_path))
    client = TestClient(app)
    response = client.post("/uploads", files=[("files", ("guide.md", b"# Access\nVisitors stay with a host.", "text/markdown"))])
    assert response.status_code == 201
    result = response.json()
    upload_dir = Path(result["documents_path"])
    assert upload_dir.parent == tmp_path / ".forgeai_uploads"
    assert (upload_dir / "guide.md").read_text(encoding="utf-8").startswith("# Access")
    unsafe = client.post("/uploads", files=[("files", ("../guide.md", b"unsafe", "text/markdown"))])
    assert unsafe.status_code == 415


def test_vercel_frontend_and_stateless_build_chat(tmp_path: Path, monkeypatch):
    import base64

    monkeypatch.setenv("VERCEL", "1")
    client = TestClient(app)
    homepage = client.get("/")
    assert homepage.status_code == 200 and "ForgeAI" in homepage.text
    response = client.post(
        "/cloud/build",
        data={"brief": "Build a visitor access assistant for site staff", "max_iterations": "0", "unattended": "true"},
        files=[("files", ("guide.md", b"# Access\nVisitors must remain with their assigned host inside the controlled work area. Questions about entry go to the site supervisor. The supervisor records exceptions in the site log.", "text/markdown"))],
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["report"]["final_scorecard"]["case_count"] >= 20
    bundle = base64.b64decode(result["agent_bundle_base64"])
    assert bundle[:2] == b"PK"
    chat = client.post(
        "/cloud/chat",
        data={"question": "Who must visitors remain with?"},
        files={"bundle": ("agent_bundle.zip", bundle, "application/zip")},
    )
    assert chat.status_code == 200, chat.text
    assert chat.json()["citations"]
    assert client.post("/runs", json={"brief": "Build a source assistant", "documents_path": "."}).status_code == 404


def test_vercel_upload_caps_and_unsafe_filename(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    client = TestClient(app)
    unsafe = client.post(
        "/cloud/build",
        data={"brief": "Build a visitor access assistant", "max_iterations": "0"},
        files=[("files", ("../guide.md", b"unsafe", "text/markdown"))],
    )
    assert unsafe.status_code == 415
    oversized = client.post(
        "/cloud/build",
        data={"brief": "Build a visitor access assistant", "max_iterations": "0"},
        files=[("files", ("large.txt", b"x" * 1_500_001, "text/plain"))],
    )
    assert oversized.status_code == 413


def test_vercel_access_code_can_protect_compute_endpoints(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("FORGEAI_DEMO_ACCESS_KEY", "assignment-demo-key")
    client = TestClient(app)
    payload = {
        "data": {"brief": "Build a visitor access assistant"},
        "files": [("files", ("guide.md", b"# Site\nVisitors check in with the host.", "text/markdown"))],
    }
    denied = client.post("/cloud/build", **payload)
    assert denied.status_code == 401
    payload["data"]["access_code"] = "wrong"
    wrong = client.post("/cloud/build", **payload)
    assert wrong.status_code == 401


def test_api_build_export_and_chat_round_trip(tmp_path: Path, monkeypatch):
    docs = tmp_path / "source_docs"
    make_corpus(docs)
    out = tmp_path / "artifacts"
    monkeypatch.setenv("FORGEAI_DOCUMENT_ROOT", str(tmp_path))
    monkeypatch.setenv("FORGEAI_ARTIFACT_ROOT", str(out))
    monkeypatch.setenv("FORGEAI_DB_PATH", str(tmp_path / "api.sqlite3"))
    client = TestClient(app)
    response = client.post("/runs", json={"brief": "Build a visitor access assistant for site staff", "documents_path": str(docs), "max_iterations": 0})
    assert response.status_code == 200
    result = response.json()
    run_dir = Path(result["output_dir"])
    assert (run_dir / "agent_bundle.zip").exists()
    bundle = client.get(f"/runs/{result['run_id']}/bundle")
    assert bundle.status_code == 200 and bundle.content[:2] == b"PK"
    loaded = AgentRuntime.from_bundle(run_dir / "agent_bundle.zip")
    assert loaded.ask("Who must visitors stay with?").citations
    chat = client.post("/chat", json={"agent_path": str(run_dir / "agent_definition.json"), "documents_path": str(run_dir / "knowledge"), "question": "Who must visitors stay with?"})
    assert chat.status_code == 200
    assert chat.json()["citations"]


def test_bundle_loader_rejects_zip_slip(tmp_path: Path):
    bundle_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(bundle_path, "w") as archive:
        archive.writestr("../outside.txt", "unsafe")
    with pytest.raises(ValueError, match="unsafe path"):
        AgentRuntime.from_bundle(bundle_path)

