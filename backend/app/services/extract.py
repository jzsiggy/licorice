"""Supported document types + text extraction.

We only track a fixed set of document types — text, CSV, PDF, Word (.docx), and
worksheets (.xlsx). Anything else (images, archives, etc.) is rejected on upload
and skipped from email attachments. ``is_supported`` is the single allow-list
used everywhere; ``extract_text`` pulls plain text for diffing and embedding.
"""

import logging
from io import BytesIO

logger = logging.getLogger(__name__)

# The only file types the product tracks. Keep extensions and content-type
# fragments in sync.
SUPPORTED_EXTENSIONS = (".txt", ".csv", ".pdf", ".docx", ".xlsx")
_SUPPORTED_CT_FRAGMENTS = (
    "pdf",
    "wordprocessingml",  # .docx
    "spreadsheetml",  # .xlsx
    "csv",
    "text/plain",
)


def is_supported(filename: str | None, content_type: str | None = None) -> bool:
    name = (filename or "").lower()
    if name.endswith(SUPPORTED_EXTENSIONS):
        return True
    ct = (content_type or "").lower()
    return any(frag in ct for frag in _SUPPORTED_CT_FRAGMENTS)


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()


def _docx(data: bytes) -> str:
    import docx

    doc = docx.Document(BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def _xlsx(data: bytes) -> str:
    import openpyxl

    wb = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True)
    parts: list[str] = []
    for ws in wb.worksheets:
        parts.append(f"# {ws.title}")
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None]
            if cells:
                parts.append(" | ".join(cells))
    wb.close()
    return "\n".join(parts).strip()


def extract_text(data: bytes, filename: str | None, content_type: str | None = None) -> str:
    """Best-effort text extraction for supported types. Returns "" if unsupported/failed."""
    name = (filename or "").lower()
    ct = (content_type or "").lower()
    try:
        if name.endswith(".pdf") or "pdf" in ct:
            return _pdf(data)
        if name.endswith(".docx") or "wordprocessingml" in ct:
            return _docx(data)
        if name.endswith(".xlsx") or "spreadsheetml" in ct:
            return _xlsx(data)
        if name.endswith((".txt", ".csv")) or ct.startswith("text/") or "csv" in ct:
            return data.decode("utf-8", "ignore").strip()
        return ""
    except Exception:  # noqa: BLE001 — extraction is best-effort, never fatal
        logger.exception("Text extraction failed for %s (%s)", filename, content_type)
        return ""
