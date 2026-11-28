"""Safe ingestion and metadata-preserving chunking for supported office formats."""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

SUPPORTED = {".txt", ".md", ".csv", ".pdf", ".docx"}
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_CORPUS_BYTES = 100 * 1024 * 1024


@dataclass(frozen=True)
class SourceDocument:
    source: str
    text: str
    locator: str
    content_hash: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source: str
    locator: str
    text: str


def _safe_files(root: Path) -> list[Path]:
    base = root.resolve(strict=True)
    if not base.is_dir():
        raise ValueError("documents_path must point to a directory")
    files: list[Path] = []
    total = 0
    for candidate in sorted(base.rglob("*")):
        if not candidate.is_file():
            continue
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(base):
            raise ValueError(f"Path escapes the document folder: {candidate.name}")
        if candidate.suffix.lower() not in SUPPORTED:
            continue
        size = candidate.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ValueError(f"File exceeds 20 MB limit: {candidate.name}")
        total += size
        if total > MAX_CORPUS_BYTES:
            raise ValueError("Document folder exceeds 100 MB total limit")
        files.append(candidate)
    return files


def _parse(path: Path) -> list[tuple[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return [("document", path.read_text(encoding="utf-8", errors="replace"))]
    if suffix == ".md":
        text = path.read_text(encoding="utf-8", errors="replace")
        sections: list[tuple[str, str]] = []
        heading = ""
        body: list[str] = []
        for line in text.splitlines():
            if re.match(r"^\s{0,3}#{1,6}\s+", line):
                if body:
                    sections.append((f"section: {heading}" if heading else "introduction", "\n".join(body)))
                    body = []
                heading = re.sub(r"^\s{0,3}#{1,6}\s+", "", line).strip()
            else:
                body.append(line)
        if body:
            sections.append((f"section: {heading}" if heading else "document", "\n".join(body)))
        return sections or [("document", text)]
    if suffix == ".csv":
        rows = []
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                if not reader.fieldnames:
                    return []
                if len(reader.fieldnames) != len(set(reader.fieldnames)):
                    raise ValueError(f"Duplicate CSV columns in {path.name}")
                for number, row in enumerate(reader, 2):
                    if None in row or any(value is None for value in row.values()):
                        raise ValueError(f"Malformed CSV row {number} in {path.name}")
                    pairs = [f"{key}: {value}" for key, value in row.items()]
                    rows.append((f"row {number}", "; ".join(pairs)))
        except csv.Error as exc:
            raise ValueError(f"Malformed CSV in {path.name}: {exc}") from exc
        return rows
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader

            return [
                (f"page {i}", page.extract_text() or "")
                for i, page in enumerate(PdfReader(path).pages, 1)
            ]
        except Exception as exc:
            raise ValueError(f"Could not parse PDF {path.name}: {exc}") from exc
    if suffix == ".docx":
        try:
            from docx import Document

            doc = Document(path)
            sections = []
            current_heading = "document"
            for i, para in enumerate(doc.paragraphs, 1):
                if para.text.strip():
                    style = para.style.name if para.style else "paragraph"
                    if style.startswith("Heading") or style == "Title":
                        current_heading = f"section: {para.text.strip()}"
                    sections.append((f"{current_heading}, paragraph {i}", para.text.strip()))
            for i, table in enumerate(doc.tables, 1):
                for rownum, row in enumerate(table.rows, 1):
                    sections.append((f"table {i}, row {rownum}", " | ".join(c.text for c in row.cells)))
            return sections
        except Exception as exc:
            raise ValueError(f"Could not parse DOCX {path.name}: {exc}") from exc
    return []


def ingest(root: str | Path) -> list[SourceDocument]:
    base = Path(root).resolve(strict=True)
    docs: list[SourceDocument] = []
    for path in _safe_files(base):
        for locator, text in _parse(path):
            content = text.strip()
            if content:
                digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                docs.append(SourceDocument(path.relative_to(base).as_posix(), content, locator, digest))
    return docs


def chunk_documents(docs: list[SourceDocument], size: int = 800, overlap: int = 120) -> list[Chunk]:
    if size < 80 or overlap < 0 or overlap >= size:
        raise ValueError("Require size >= 80 and 0 <= overlap < size")
    chunks: list[Chunk] = []
    for doc in docs:
        text = re.sub(r"\s+", " ", doc.text).strip()
        start = 0
        index = 0
        while start < len(text):
            end = min(len(text), start + size)
            if end < len(text):
                boundary = text.rfind(" ", start, end)
                if boundary > start + size // 2:
                    end = boundary
            part = text[start:end].strip()
            if part:
                digest = hashlib.sha1(f"{doc.source}:{doc.locator}:{index}:{part}".encode()).hexdigest()[:10]
                chunks.append(Chunk(f"c-{digest}", doc.source, doc.locator, part))
            if end == len(text):
                break
            start = max(start + 1, end - overlap)
            index += 1
    return chunks


def document_manifest(docs: list[SourceDocument]) -> list[dict[str, str]]:
    return [{"source": d.source, "locator": d.locator, "sha256": d.content_hash} for d in docs]

