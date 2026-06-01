import io

import docx
import openpyxl

from app.services.extract import extract_text, is_supported


def test_is_supported_allow_list():
    assert is_supported("a.txt", "text/plain")
    assert is_supported("a.csv", None)
    assert is_supported("spa.pdf", "application/pdf")
    assert is_supported("spa.docx", None)
    assert is_supported("model.xlsx", None)
    # Rejected types — not tracked.
    assert not is_supported("photo.png", "image/png")
    assert not is_supported("archive.zip", "application/zip")
    assert not is_supported("notes.md", "text/markdown")  # md not allow-listed
    # Recognized by content type even without a clear extension.
    assert is_supported("ambiguous", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def test_extract_xlsx():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cap Table"
    ws.append(["Holder", "Shares"])
    ws.append(["Founders", 1000000])
    buf = io.BytesIO()
    wb.save(buf)
    text = extract_text(buf.getvalue(), "captable.xlsx", None)
    assert "Cap Table" in text
    assert "Holder | Shares" in text
    assert "Founders | 1000000" in text


def test_extract_plain_text():
    data = b"The cap is 10 percent."
    assert extract_text(data, "note.txt", "text/plain") == "The cap is 10 percent."


def test_extract_docx_paragraphs_and_tables():
    d = docx.Document()
    d.add_paragraph("Section 9 Indemnification.")
    table = d.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Cap"
    table.rows[0].cells[1].text = "15%"
    buf = io.BytesIO()
    d.save(buf)

    text = extract_text(
        buf.getvalue(),
        "spa.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert "Section 9 Indemnification." in text
    assert "Cap | 15%" in text


def test_extract_unsupported_returns_empty():
    # Random binary that isn't valid UTF-8 and isn't a known type.
    assert extract_text(b"\xff\xfe\x00\x01", "image.bin", "application/octet-stream") == ""
