"""The client chatbot must never be able to retrieve internal content."""

import uuid

from app.core.db import SessionLocal
from app.models.deal import Deal, DealType
from app.models.document import Document, DocumentVersion, VersionOrigin, VersionStatus
from app.models.embedding import SourceType
from app.services.indexing import index_source
from app.services.retrieval import client_published_chunks


def test_client_retrieval_excludes_internal_and_unpublished():
    db = SessionLocal()
    try:
        deal = Deal(
            org_id="firm-test", name="D", type=DealType.buy_side_mna,
            project_email=f"{uuid.uuid4().hex}@x.com",
        )
        db.add(deal)
        db.flush()

        # A published document — the only thing a client may see.
        doc = Document(deal_id=deal.id, title="Published SPA")
        db.add(doc)
        db.flush()
        pub = DocumentVersion(
            document_id=doc.id, deal_id=deal.id, version_no=1, s3_key="k", filename="spa.txt",
            status=VersionStatus.published, origin=VersionOrigin.uploaded,
            extracted_text="ALPHA published purchase price clause",
        )
        db.add(pub)
        # A DRAFT version (assistant draft) — must be excluded.
        draft = DocumentVersion(
            document_id=doc.id, deal_id=deal.id, version_no=2, s3_key="", filename="draft.txt",
            status=VersionStatus.draft, origin=VersionOrigin.assistant,
            extracted_text="BETA secret draft strategy",
        )
        db.add(draft)
        db.flush()

        # Index published doc, draft doc, an internal email, and a touchpoint.
        index_source(db, deal_id=deal.id, source_type=SourceType.document_version,
                     source_id=pub.id, text="ALPHA published purchase price clause")
        index_source(db, deal_id=deal.id, source_type=SourceType.document_version,
                     source_id=draft.id, text="BETA secret draft strategy")
        index_source(db, deal_id=deal.id, source_type=SourceType.email,
                     source_id=uuid.uuid4(), text="GAMMA privileged email from counsel")
        index_source(db, deal_id=deal.id, source_type=SourceType.touchpoint,
                     source_id=uuid.uuid4(), text="DELTA internal strategy note")
        db.commit()

        # Even a query aimed straight at the internal content returns only the
        # published document chunk.
        hits = client_published_chunks(db, deal, "secret strategy email note draft", k=10)
        texts = " ".join(h.text for h in hits)
        assert "ALPHA" in texts
        assert "BETA" not in texts  # draft excluded
        assert "GAMMA" not in texts  # email excluded
        assert "DELTA" not in texts  # touchpoint excluded
        assert all(h.source_type == SourceType.document_version for h in hits)
        assert all(h.source_id == pub.id for h in hits)
    finally:
        db.close()
