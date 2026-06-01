import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId, CurrentUser
from app.models.diligence import (
    CandidateStatus,
    DDFinding,
    DDFindingCandidate,
    DDItem,
)
from app.models.document import Document, DocumentVersion
from app.schemas.diligence import (
    AcceptIn,
    CandidateOut,
    DDItemIn,
    DDItemOut,
    DDItemUpdate,
    DocRef,
    FindingOut,
)
from app.services.checklists import generate_dd_checklist

router = APIRouter(prefix="/deals/{deal_id}/dd", tags=["diligence"])

_SEVERITY_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


def _doc_refs(db: Session, item: DDItem) -> list[DocRef]:
    refs = []
    for ver in item.documents:
        doc = db.get(Document, ver.document_id)
        refs.append(
            DocRef(
                document_id=ver.document_id,
                version_id=ver.id,
                version_no=ver.version_no,
                title=doc.title if doc else ver.filename,
                filename=ver.filename,
            )
        )
    return refs


def _item_out(db: Session, item: DDItem) -> DDItemOut:
    return DDItemOut(
        id=item.id,
        deal_id=item.deal_id,
        category=item.category,
        title=item.title,
        description=item.description,
        status=item.status,
        priority=item.priority,
        assignee=item.assignee,
        uploader_note=item.uploader_note,
        not_applicable=item.not_applicable,
        documents=_doc_refs(db, item),
        pending_candidates=sum(
            1 for c in item.candidates if c.status == CandidateStatus.pending
        ),
        finding_count=len(item.findings),
        created_at=item.created_at,
    )


def _finding_out(db: Session, f: DDFinding) -> FindingOut:
    item = db.get(DDItem, f.dd_item_id)
    ver = db.get(DocumentVersion, f.document_version_id) if f.document_version_id else None
    return FindingOut(
        id=f.id,
        dd_item_id=f.dd_item_id,
        item_title=item.title if item else "",
        category=item.category if item else None,
        severity=f.severity,
        note=f.note,
        location=f.location,
        document_id=ver.document_id if ver else None,
        document_version_id=f.document_version_id,
        created_at=f.created_at,
    )


def _load_item(db: Session, deal_id: uuid.UUID, item_id: uuid.UUID) -> DDItem:
    item = db.get(DDItem, item_id)
    if item is None or item.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "DD item not found")
    return item


@router.get("/items", response_model=list[DDItemOut])
def list_items(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    items = db.scalars(
        select(DDItem)
        .where(DDItem.deal_id == deal_id)
        .options(
            selectinload(DDItem.documents),
            selectinload(DDItem.candidates),
            selectinload(DDItem.findings),
        )
        .order_by(DDItem.category, DDItem.created_at)
    ).all()
    return [_item_out(db, i) for i in items]


@router.post("/items", response_model=DDItemOut, status_code=status.HTTP_201_CREATED)
def create_item(deal_id: uuid.UUID, payload: DDItemIn, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    item = DDItem(
        deal_id=deal_id,
        category=payload.category,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        assignee=payload.assignee,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _item_out(db, item)


@router.post("/generate-checklist", response_model=list[DDItemOut], status_code=status.HTTP_201_CREATED)
def generate_checklist(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Generate a deal-type starter checklist the attorney can then prune."""
    deal = load_deal(db, deal_id, org_id)
    created = []
    for spec in generate_dd_checklist(deal.type):
        item = DDItem(
            deal_id=deal_id,
            category=spec["category"],
            title=spec["title"],
            description=spec.get("description"),
        )
        db.add(item)
        created.append(item)
    db.commit()
    return [_item_out(db, db.get(DDItem, i.id)) for i in created]


@router.patch("/items/{item_id}", response_model=DDItemOut)
def update_item(
    deal_id: uuid.UUID, item_id: uuid.UUID, payload: DDItemUpdate, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    item = _load_item(db, deal_id, item_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return _item_out(db, item)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(deal_id: uuid.UUID, item_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    item = _load_item(db, deal_id, item_id)
    db.delete(item)
    db.commit()


# --- Findings review (the human gate) ---


@router.get("/candidates", response_model=list[CandidateOut])
def list_candidates(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Pending AI-proposed findings awaiting attorney review."""
    load_deal(db, deal_id, org_id)
    cands = db.scalars(
        select(DDFindingCandidate)
        .where(
            DDFindingCandidate.deal_id == deal_id,
            DDFindingCandidate.status == CandidateStatus.pending,
        )
        .order_by(DDFindingCandidate.created_at.desc())
    ).all()
    out = []
    for c in cands:
        ver = db.get(DocumentVersion, c.document_version_id) if c.document_version_id else None
        out.append(
            CandidateOut(
                id=c.id,
                dd_item_id=c.dd_item_id,
                document_version_id=c.document_version_id,
                document_id=ver.document_id if ver else None,
                severity=c.severity,
                note=c.note,
                location=c.location,
                status=c.status,
                created_at=c.created_at,
            )
        )
    return out


@router.post("/candidates/{candidate_id}/accept", response_model=FindingOut)
def accept_candidate(
    deal_id: uuid.UUID,
    candidate_id: uuid.UUID,
    payload: AcceptIn,
    db: DbSession,
    org_id: CurrentOrgId,
    user: CurrentUser,
):
    """Accept a candidate into the clean, human-authored findings table."""
    load_deal(db, deal_id, org_id)
    cand = db.get(DDFindingCandidate, candidate_id)
    if cand is None or cand.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")

    finding = DDFinding(
        deal_id=deal_id,
        dd_item_id=cand.dd_item_id,
        severity=payload.severity or cand.severity,
        note=payload.note or cand.note,
        location=cand.location,
        document_version_id=cand.document_version_id,
        author_user_id=user.id,
    )
    db.add(finding)
    cand.status = CandidateStatus.accepted
    db.commit()
    db.refresh(finding)
    return _finding_out(db, finding)


@router.post("/candidates/{candidate_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_candidate(
    deal_id: uuid.UUID, candidate_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    cand = db.get(DDFindingCandidate, candidate_id)
    if cand is None or cand.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")
    cand.status = CandidateStatus.dismissed
    db.commit()


@router.get("/findings", response_model=list[FindingOut])
def list_findings(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Accepted findings across the deal, highest severity first."""
    load_deal(db, deal_id, org_id)
    findings = db.scalars(
        select(DDFinding).where(DDFinding.deal_id == deal_id)
    ).all()
    out = [_finding_out(db, f) for f in findings]
    out.sort(key=lambda x: _SEVERITY_RANK.get(x.severity.value, 0), reverse=True)
    return out
