import uuid

from app.core.db import SessionLocal
from app.llm import folder_route
from app.models.deal import Deal, DealType
from app.models.document import Document, DocumentVersion, VersionOrigin, VersionStatus
from app.models.external import ExternalAccessGrant, ExternalRole
from app.models.folder import DocumentFolder
from app.services.doc_view import document_dto, version_provenance


def _seed_deal(db) -> Deal:
    deal = Deal(
        org_id="firm-test",
        name="D",
        type=DealType.buy_side_mna,
        project_email=f"{uuid.uuid4().hex}@deals.licorice.ai",
    )
    db.add(deal)
    db.flush()
    return deal


def _version(db, doc, deal, no, *, source=None, origin=VersionOrigin.uploaded, grant_id=None):
    v = DocumentVersion(
        document_id=doc.id,
        deal_id=deal.id,
        version_no=no,
        s3_key=f"k/{no}",
        filename=f"file-v{no}.pdf",
        content_type="application/pdf",
        extracted_text=f"text v{no}",
        status=VersionStatus.published,
        origin=origin,
        source=source,
        grant_id=grant_id,
    )
    db.add(v)
    db.flush()
    doc.current_version_id = v.id
    return v


def test_document_dto_folder_kind_and_counts():
    db = SessionLocal()
    try:
        deal = _seed_deal(db)
        folder = DocumentFolder(deal_id=deal.id, name="Purchase Agreement")
        db.add(folder)
        db.flush()
        doc = Document(deal_id=deal.id, title="SPA", folder_id=folder.id)
        db.add(doc)
        db.flush()
        _version(db, doc, deal, 1, source=None)  # manual
        _version(db, doc, deal, 2, source="email")  # emailed revision
        db.commit()

        dto = document_dto(db, doc)
        assert dto.kind == "folder"
        assert dto.version_count == 2
        assert dto.folder_id == folder.id
        assert dto.latest_filename == "file-v2.pdf"
        assert dto.latest_provenance.kind == "email"
    finally:
        db.rollback()
        db.close()


def test_diligence_kind_and_data_room_provenance():
    db = SessionLocal()
    try:
        deal = _seed_deal(db)
        grant = ExternalAccessGrant(
            deal_id=deal.id, role=ExternalRole.data_room_uploader, email="seller@target.com"
        )
        db.add(grant)
        db.flush()
        doc = Document(deal_id=deal.id, title="Cap table")
        db.add(doc)
        db.flush()
        v = _version(db, doc, deal, 1, source="data room", grant_id=grant.id)
        db.commit()

        dto = document_dto(db, doc)
        assert dto.kind == "diligence"  # came through the data room
        prov = version_provenance(db, v)
        assert prov.kind == "data_room"
        assert prov.actor == "seller@target.com"
    finally:
        db.rollback()
        db.close()


def test_folder_route_falls_back_when_claude_off(monkeypatch):
    monkeypatch.setattr(folder_route, "complete", lambda **kw: None)
    assert folder_route.route_to_folder("some text", "agreement.pdf", []) == folder_route.DEFAULT_FOLDER


def test_folder_route_parses_json(monkeypatch):
    monkeypatch.setattr(
        folder_route, "complete", lambda **kw: '{"folder": "Disclosure Schedules", "is_new": true}'
    )
    assert folder_route.route_to_folder("x", "f.pdf", []) == "Disclosure Schedules"
