"""Small FastAPI facade; business logic remains in the shared factory service."""

from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from forgeai.ingestion import MAX_CORPUS_BYTES, MAX_FILE_BYTES, SUPPORTED, chunk_documents, ingest
from forgeai.orchestrator import run_factory
from forgeai.persistence import RunStore
from forgeai.providers import provider_profile
from forgeai.runtime import AgentRuntime
from forgeai.schemas import ChatRequest, PipelineRequest

app = FastAPI(title="ForgeAI Agent Factory", version="0.1.0", description="Evidence-first agent generation and evaluation")
UPLOAD_FILES_REQUIRED = File(...)
CLOUD_FILES_REQUIRED = File(...)
CLOUD_BUNDLE_REQUIRED = File(...)
CLOUD_MAX_CORPUS_BYTES = 1_500_000
CLOUD_MAX_BUNDLE_BYTES = 2_500_000
WEB_ROOT = Path(__file__).resolve().parents[1] / "web"


def _require_local_api():
    if os.getenv("VERCEL") == "1":
        raise HTTPException(status_code=404, detail="Use the stateless /cloud endpoints on Vercel")


def _check_cloud_access(access_code: str):
    expected = os.getenv("FORGEAI_DEMO_ACCESS_KEY", "")
    if expected and not secrets.compare_digest(access_code, expected):
        raise HTTPException(status_code=401, detail="Enter the demo access code configured by the project owner")


def _stage_cloud_uploads(files: list[UploadFile], target: Path) -> list[str]:
    if not files or len(files) > 100:
        raise HTTPException(status_code=400, detail="Upload between 1 and 100 files")
    target.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    names: list[str] = []
    total = 0
    try:
        for upload in files:
            name = upload.filename or ""
            suffix = Path(name).suffix.lower()
            if not name or Path(name).name != name or any(c in name for c in ("/", "\\", ":", "\x00")) or suffix not in SUPPORTED:
                raise HTTPException(status_code=415, detail=f"Unsupported or unsafe filename: {name[:120]}")
            if name.casefold() in seen:
                raise HTTPException(status_code=400, detail=f"Duplicate filename: {name[:120]}")
            seen.add(name.casefold())
            names.append(name)
            size = 0
            with (target / name).open("xb") as destination:
                while block := upload.file.read(64 * 1024):
                    size += len(block)
                    total += len(block)
                    if size > MAX_FILE_BYTES:
                        raise HTTPException(status_code=413, detail=f"{name} exceeds the 20 MiB per-file limit")
                    if total > CLOUD_MAX_CORPUS_BYTES:
                        raise HTTPException(status_code=413, detail="Vercel demo uploads are limited to 1.5 MB total")
                    destination.write(block)
        return names
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    finally:
        for upload in files:
            upload.file.close()


def _documents_path(value: str) -> Path:
    root = Path(os.getenv("FORGEAI_DOCUMENT_ROOT", Path.cwd())).resolve()
    target = Path(value).resolve(strict=True)
    if not target.is_relative_to(root) or not target.is_dir():
        raise HTTPException(status_code=400, detail="documents_path must be a folder under FORGEAI_DOCUMENT_ROOT")
    return target


def _knowledge_path(value: str) -> Path:
    target = Path(value).resolve(strict=True)
    permitted_roots = [Path(os.getenv("FORGEAI_DOCUMENT_ROOT", Path.cwd())).resolve(), Path(os.getenv("FORGEAI_ARTIFACT_ROOT", "artifacts")).resolve()]
    if not target.is_dir() or not any(target.is_relative_to(root) for root in permitted_roots):
        raise HTTPException(status_code=400, detail="documents_path must be inside the document or artifact root")
    return target


@app.post("/uploads", status_code=201)
async def upload_documents(files: list[UploadFile] = UPLOAD_FILES_REQUIRED):
    """Store a bounded document set under a server-generated folder in the configured root."""
    _require_local_api()
    if not files or len(files) > 100:
        raise HTTPException(status_code=400, detail="Upload between 1 and 100 files")
    root = Path(os.getenv("FORGEAI_DOCUMENT_ROOT", Path.cwd())).resolve()
    upload_id = uuid.uuid4().hex
    upload_root = root / ".forgeai_uploads"
    target = (upload_root / upload_id).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Upload location is invalid")
    target.mkdir(parents=True, exist_ok=False)
    total = 0
    names = set()
    try:
        for upload in files:
            name = upload.filename or ""
            suffix = Path(name).suffix.lower()
            if not name or Path(name).name != name or any(char in name for char in ("/", "\\", ":", "\x00")) or suffix not in SUPPORTED:
                raise HTTPException(status_code=415, detail=f"Unsupported or unsafe filename: {name[:120]}")
            if name.casefold() in names:
                raise HTTPException(status_code=400, detail=f"Duplicate filename: {name[:120]}")
            names.add(name.casefold())
            file_size = 0
            with (target / name).open("xb") as destination:
                while block := await upload.read(64 * 1024):
                    file_size += len(block)
                    total += len(block)
                    if file_size > MAX_FILE_BYTES:
                        raise HTTPException(status_code=413, detail=f"{name} exceeds the 20 MiB per-file limit")
                    if total > MAX_CORPUS_BYTES:
                        raise HTTPException(status_code=413, detail="The upload exceeds the 100 MiB total limit")
                    destination.write(block)
        if not any(path.is_file() for path in target.iterdir()):
            raise HTTPException(status_code=400, detail="No documents were received")
        return {"upload_id": upload_id, "documents_path": str(target), "files": sorted(names), "bytes": total}
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    finally:
        for upload in files:
            await upload.close()


@app.get("/health")
def health():
    profile = provider_profile()
    return {"status": "ok", "provider": profile["provider"], "llm_configured": profile["provider"] == "ollama", "llm_connectivity": "not_checked"}


@app.post("/runs")
def create_run(request: PipelineRequest):
    _require_local_api()
    try:
        payload = request.model_dump()
        payload["documents_path"] = str(_documents_path(request.documents_path))
        return run_factory(PipelineRequest.model_validate(payload), output_root=os.getenv("FORGEAI_ARTIFACT_ROOT", "artifacts"), db_path=os.getenv("FORGEAI_DB_PATH", "forgeai.sqlite3"))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail={"error": type(exc).__name__, "message": str(exc)[:500]}) from exc


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    _require_local_api()
    if not run_id.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid run ID")
    events = RunStore(os.getenv("FORGEAI_DB_PATH", "forgeai.sqlite3")).events(run_id)
    if not events:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run_id": run_id, "events": events}


@app.get("/runs/{run_id}/bundle")
def download_bundle(run_id: str):
    _require_local_api()
    if not run_id.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid run ID")
    root = Path(os.getenv("FORGEAI_ARTIFACT_ROOT", "artifacts")).resolve()
    path = (root / run_id / "agent_bundle.zip").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="Agent bundle not found")
    return FileResponse(path, filename=f"forgeai-{run_id}-agent.zip", media_type="application/zip")


@app.post("/chat")
def chat(payload: ChatRequest):
    _require_local_api()
    try:
        artifact_root = Path(os.getenv("FORGEAI_ARTIFACT_ROOT", "artifacts")).resolve()
        agent = Path(payload.agent_path).resolve(strict=True)
        if not agent.is_relative_to(artifact_root) or not agent.is_file():
            raise HTTPException(status_code=400, detail="agent_path must be a file under FORGEAI_ARTIFACT_ROOT")
        docs = _knowledge_path(payload.documents_path)
        chunks = chunk_documents(ingest(docs))
        return AgentRuntime.load(agent, chunks, docs).ask(payload.question.strip()).model_dump()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail={"error": type(exc).__name__, "message": str(exc)[:500]}) from exc


@app.post("/cloud/build")
def cloud_build(
    brief: str = Form(..., min_length=10, max_length=10_000),
    files: list[UploadFile] = CLOUD_FILES_REQUIRED,
    max_iterations: int = Form(1, ge=0, le=3),
    unattended: bool = Form(True),
    access_code: str = Form("", max_length=256),
):
    """Run an isolated, stateless build and return its evidence and portable bundle."""
    _check_cloud_access(access_code)
    with tempfile.TemporaryDirectory(prefix="forgeai-vercel-") as temporary:
        root = Path(temporary)
        documents = root / "documents"
        names = _stage_cloud_uploads(files, documents)
        run_id = f"web-{uuid.uuid4().hex[:12]}"
        try:
            result = run_factory(
                PipelineRequest(
                    brief=brief.strip(), documents_path=str(documents), unattended=unattended,
                    max_iterations=max_iterations, model_provider="deterministic", run_id=run_id,
                ),
                output_root=root / "artifacts",
                db_path=root / "history.sqlite3",
            )
            output = Path(result["output_dir"])
            bundle = (output / "agent_bundle.zip").read_bytes()
            if len(bundle) > CLOUD_MAX_BUNDLE_BYTES:
                raise HTTPException(status_code=413, detail="Generated bundle exceeds the hosted 2.5 MB download limit. Use the local app for larger corpora.")
            response = {
                "run_id": run_id,
                "files": names,
                "report": result["report"],
                "requirements": result["requirements"],
                "definition": result["definition"],
                "groundability": result["groundability"],
                "evaluation_set": json.loads((output / "evaluation_set.json").read_text(encoding="utf-8")),
                "evaluation_results": json.loads((output / "evaluation_results.json").read_text(encoding="utf-8")),
                "evaluation_transcript": json.loads((output / "evaluation_transcript.json").read_text(encoding="utf-8")),
                "quality_report_markdown": (output / "quality_report.md").read_text(encoding="utf-8"),
                "agent_bundle_base64": base64.b64encode(bundle).decode("ascii"),
            }
            if len(json.dumps(response, ensure_ascii=False).encode("utf-8")) > 4_000_000:
                raise HTTPException(status_code=413, detail="The generated response is too large for a Vercel Function. Use fewer or smaller source files.")
            return response
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=422, detail={"error": type(exc).__name__, "message": str(exc)[:500]}) from exc


@app.post("/cloud/chat")
def cloud_chat(
    question: str = Form(..., min_length=1, max_length=5_000),
    bundle: UploadFile = CLOUD_BUNDLE_REQUIRED,
    access_code: str = Form("", max_length=256),
):
    """Load a browser-held portable bundle in a fresh temp directory for each chat turn."""
    _check_cloud_access(access_code)
    temporary = tempfile.TemporaryDirectory(prefix="forgeai-chat-")
    try:
        path = Path(temporary.name) / "agent_bundle.zip"
        size = 0
        with path.open("xb") as destination:
            while block := bundle.file.read(64 * 1024):
                size += len(block)
                if size > CLOUD_MAX_BUNDLE_BYTES:
                    raise HTTPException(status_code=413, detail="Agent bundle exceeds the hosted 2.5 MB limit")
                destination.write(block)
        runtime = AgentRuntime.from_bundle(path)
        return runtime.ask(question.strip()).model_dump()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail={"error": type(exc).__name__, "message": str(exc)[:500]}) from exc
    finally:
        bundle.file.close()
        temporary.cleanup()


if WEB_ROOT.is_dir():
    app.mount("/", StaticFiles(directory=WEB_ROOT, html=True), name="web")
