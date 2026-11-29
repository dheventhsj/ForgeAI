import zipfile
from pathlib import Path

import pytest

from forgeai import ingestion
from forgeai.ingestion import MAX_FILE_BYTES, ingest


def write_simple_pdf(path: Path, text: str):
    stream = f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(pdf)


def write_simple_docx(path: Path):
    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
    </Types>'''
    relationships = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
    </Relationships>'''
    document = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Site policy</w:t></w:r></w:p>
        <w:p><w:r><w:t>Visitors remain with their assigned host inside the facility.</w:t></w:r></w:p>
        <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Badge</w:t></w:r></w:p></w:tc>
          <w:tc><w:p><w:r><w:t>Required</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        <w:sectPr/>
      </w:body>
    </w:document>'''
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", document)


def test_pdf_and_docx_parsing_preserve_locators(tmp_path: Path):
    write_simple_pdf(tmp_path / "manual.pdf", "Leave requests require manager approval")
    write_simple_docx(tmp_path / "guide.docx")
    docs = ingest(tmp_path)
    assert any(doc.source == "manual.pdf" and doc.locator == "page 1" and "manager approval" in doc.text for doc in docs)
    assert any(doc.source == "guide.docx" and doc.locator.startswith("section: Site policy") and "Visitors remain" in doc.text for doc in docs)
    assert any(doc.source == "guide.docx" and doc.locator == "table 1, row 1" and "Badge | Required" in doc.text for doc in docs)


def test_corrupt_pdf_and_oversized_file_are_reported(tmp_path: Path):
    (tmp_path / "broken.pdf").write_bytes(b"not a pdf")
    with pytest.raises(ValueError, match="Could not parse PDF"):
        ingest(tmp_path)
    (tmp_path / "broken.pdf").unlink()
    oversized = tmp_path / "large.txt"
    with oversized.open("wb") as stream:
        stream.seek(MAX_FILE_BYTES)
        stream.write(b"x")
    with pytest.raises(ValueError, match="20 MB"):
        ingest(tmp_path)


def test_malformed_csv_is_not_silently_accepted(tmp_path: Path):
    (tmp_path / "bad.csv").write_text("sku,price\nABC-123,19,unexpected\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed CSV row"):
        ingest(tmp_path)


def test_docx_expanded_archive_limit_is_enforced(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ingestion, "MAX_DOCX_EXPANDED_BYTES", 100)
    write_simple_docx(tmp_path / "oversized.docx")
    with pytest.raises(ValueError, match="expands beyond the configured"):
        ingest(tmp_path)
