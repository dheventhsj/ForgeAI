"""Small FastAPI facade; business logic remains in the shared factory service."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from forgeai.ingestion import MAX_CORPUS_BYTES, MAX_FILE_BYTES, SUPPORTED, chunk_documents, ingest
from forgeai.orchestrator import run_factory
from forgeai.persistence import RunStore
from forgeai.providers import provider_profile
from forgeai.runtime import AgentRuntime
from forgeai.schemas import ChatRequest, PipelineRequest

app = FastAPI(title="ForgeAI Agent Factory", version="0.1.0", description="Evidence-first agent generation and evaluation")
UPLOAD_FILES_REQUIRED = File(...)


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
    if not run_id.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid run ID")
    events = RunStore(os.getenv("FORGEAI_DB_PATH", "forgeai.sqlite3")).events(run_id)
    if not events:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run_id": run_id, "events": events}


@app.get("/runs/{run_id}/bundle")
def download_bundle(run_id: str):
    if not run_id.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid run ID")
    root = Path(os.getenv("FORGEAI_ARTIFACT_ROOT", "artifacts")).resolve()
    path = (root / run_id / "agent_bundle.zip").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="Agent bundle not found")
    return FileResponse(path, filename=f"forgeai-{run_id}-agent.zip", media_type="application/zip")


@app.post("/chat")
def chat(payload: ChatRequest):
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

