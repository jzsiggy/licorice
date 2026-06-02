import uuid

from app.core.db import SessionLocal
from app.models.deal import Deal
from app.models.document import Document, DocumentVersion, VersionOrigin, VersionStatus
from app.models.folder import DocumentFolder
from app.models.requests import DocumentRequest, RequestItem
from app.services import checklists


def _deal(db) -> Deal:
    d = Deal(org_id="firm-test", name="D", project_email=f"{uuid.uuid4().hex}@x.com")
    db.add(d)
    db.flush()
    return d


def test_request_folder_and_item_link():
    """A request owns a folder; an uploaded doc links to its item and lands in the folder."""
    db = SessionLocal()
    try:
        deal = _deal(db)
        folder = DocumentFolder(deal_id=deal.id, name="Onboarding docs")
        db.add(folder)
        db.flush()
        req = DocumentRequest(deal_id=deal.id, name="Onboarding docs", folder_id=folder.id)
        db.add(req)
        db.flush()
        item = RequestItem(request_id=req.id, title="Passport", description="Photo ID")
        db.add(item)
        db.flush()

        # Simulate the portal upload result.
        doc = Document(deal_id=deal.id, title="passport.pdf", folder_id=folder.id)
        db.add(doc)
        db.flush()
        ver = DocumentVersion(
            document_id=doc.id, deal_id=deal.id, version_no=1, s3_key="k", filename="passport.pdf",
            content_type="application/pdf", status=VersionStatus.published,
            origin=VersionOrigin.uploaded, source="data room",
        )
        db.add(ver)
        db.flush()
        item.documents.append(ver)
        db.commit()
        db.refresh(req)

        assert req.folder_id == folder.id
        assert len(req.items) == 1
        assert req.items[0].documents[0].document_id == doc.id
        assert doc.folder_id == folder.id  # shows up in the Documents tab folder too
    finally:
        db.rollback()
        db.close()


def test_suggest_fallback_when_claude_off(monkeypatch):
    monkeypatch.setattr(checklists, "complete", lambda **kw: None)
    items = checklists.suggest_request_items("Buy-side M&A", "Corporate docs")
    assert items and all("title" in i and "description" in i for i in items)


def test_suggest_parses_json(monkeypatch):
    monkeypatch.setattr(
        checklists, "complete", lambda **kw: '[{"title":"Charter","description":"Articles"}]'
    )
    items = checklists.suggest_request_items("x", "y")
    assert items[0]["title"] == "Charter"
