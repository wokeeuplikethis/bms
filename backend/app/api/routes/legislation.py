from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.identity import User
from app.models.legislation import LawSource, LegalDocument
from app.schemas.legislation import LawSourceResponse, LegalDocumentResponse, SourceSyncResponse
from app.services.source_sync import sync_source

router = APIRouter(prefix="/legislation", tags=["legislation monitoring"])


@router.get("/sources", response_model=list[LawSourceResponse])
def list_sources(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sources = db.query(LawSource).order_by(LawSource.name.asc()).all()
    return [LawSourceResponse(
        id=str(source.id), slug=source.slug, name=source.name, owner=source.owner,
        source_type=source.source_type, content_class=source.content_class, access_mode=source.access_mode,
        website_url=source.website_url, is_enabled=source.is_enabled,
        polling_interval_minutes=source.polling_interval_minutes, last_checked_at=source.last_checked_at,
        last_success_at=source.last_success_at, last_error=source.last_error,
    ) for source in sources]


@router.get("/documents", response_model=list[LegalDocumentResponse])
def list_documents(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(LegalDocument, LawSource.name).join(LawSource, LegalDocument.source_id == LawSource.id).order_by(
        LegalDocument.published_at.desc().nullslast(), LegalDocument.first_seen_at.desc()
    ).offset(offset).limit(limit).all()
    return [LegalDocumentResponse(
        id=str(document.id), source_id=str(document.source_id), source_name=source_name,
        title=document.title, summary=document.summary, document_url=document.document_url,
        document_type=document.document_type, legal_status=document.legal_status,
        published_at=document.published_at, first_seen_at=document.first_seen_at,
    ) for document, source_name in rows]


@router.post("/sync", response_model=SourceSyncResponse)
def sync_sources(user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    sources = db.query(LawSource).filter(LawSource.is_enabled.is_(True), LawSource.access_mode.in_(["rss", "html"])).order_by(LawSource.name).all()
    results = [sync_source(db, source) for source in sources]
    return SourceSyncResponse(results=results)
