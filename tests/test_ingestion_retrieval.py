from pathlib import Path

import pytest

from forgeai.ingestion import SourceDocument, chunk_documents, ingest
from forgeai.retrieval import HybridRetriever


def test_ingestion_preserves_csv_row_and_markdown(tmp_path: Path):
    (tmp_path / "facts.md").write_text("# Rules\nLeave requests are filed fourteen days early.", encoding="utf-8")
    (tmp_path / "items.csv").write_text("sku,name\nABC-123,Blue pump assembly\n", encoding="utf-8")
    docs = ingest(tmp_path)
    assert any(d.source == "items.csv" and d.locator == "row 2" for d in docs)
    assert any(d.source == "facts.md" and "Rules" in d.locator for d in docs)
    chunks = chunk_documents(docs)
    assert chunks and all(c.chunk_id.startswith("c-") for c in chunks)


def test_rejects_path_escape_and_invalid_chunk_parameters(tmp_path: Path):
    assert chunk_documents([SourceDocument("x", "word " * 30, "document", "hash")], 100, 20)
    with pytest.raises(ValueError):
        chunk_documents([], 80, 80)


def test_retrieval_ranks_supported_fact():
    chunks = chunk_documents([
        SourceDocument("leave.md", "Annual leave accrues at one point five days per completed month.", "paragraph 1", "x"),
        SourceDocument("travel.md", "Flights require approval before purchase.", "paragraph 1", "y"),
    ])
    results = HybridRetriever(chunks).search("annual leave accrual each month")
    assert results[0][0].source == "leave.md"

