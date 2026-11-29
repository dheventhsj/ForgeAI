"""Safe ingestion and metadata-preserving chunking for supported office formats."""

from __future__ import annotations

import csv
import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

SUPPORTED = {".txt", ".md", ".csv", ".pdf", ".docx"}
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_CORPUS_BYTES = 100 * 1024 * 1024
MAX_DOCX_EXPANDED_BYTES = 40 * 1024 * 1024
MAX_DOCX_MEMBERS = 2_000
DOCX_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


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
            with zipfile.ZipFile(path) as archive:
                members = archive.infolist()
                if len(members) > MAX_DOCX_MEMBERS:
                    raise ValueError("DOCX contains too many archive members")
                expanded_size = sum(member.file_size for member in members)
                if expanded_size > MAX_DOCX_EXPANDED_BYTES:
                    raise ValueError(f"DOCX expands beyond the configured {MAX_DOCX_EXPANDED_BYTES}-byte limit")
                document_xml = archive.read("word/document.xml")
            root = ET.fromstring(document_xml)
            body = root.find(f"{DOCX_NS}body")
            if body is None:
                raise ValueError("DOCX has no document body")
            sections = []
            current_heading = "document"
            paragraph_number = 0
            table_number = 0
            for block in body:
                if block.tag == f"{DOCX_NS}p":
                    paragraph_number += 1
                    text = "".join(node.text or "" for node in block.iter(f"{DOCX_NS}t")).strip()
                    if not text:
                        continue
                    style_node = block.find(f"{DOCX_NS}pPr/{DOCX_NS}pStyle")
                    style = style_node.get(f"{DOCX_NS}val", "") if style_node is not None else ""
                    if style == "Title" or style.startswith("Heading"):
                        current_heading = f"section: {text}"
                    sections.append((f"{current_heading}, paragraph {paragraph_number}", text))
                elif block.tag == f"{DOCX_NS}tbl":
                    table_number += 1
                    for row_number, row in enumerate(block.findall(f"{DOCX_NS}tr"), 1):
                        cells = []
                        for cell in row.findall(f"{DOCX_NS}tc"):
                            cell_text = " ".join(
                                "".join(node.text or "" for node in para.iter(f"{DOCX_NS}t")).strip()
                                for para in cell.findall(f"{DOCX_NS}p")
                            ).strip()
                            cells.append(cell_text)
                        text = " | ".join(cells).strip()
                        if text:
                            sections.append((f"table {table_number}, row {row_number}", text))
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

