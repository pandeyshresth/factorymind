import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import ChatIn, DocumentOut
from app.core.config import get_settings
from app.core.deps import audit, get_current_user, require_role
from app.db.models import Document, Machine, User
from app.db.session import SessionLocal, get_db
from app.rag.answer import answer_question
from app.rag.ingest import ALLOWED_EXT, ingest_document
from app.rag.retrieve import invalidate_cache

router = APIRouter(tags=["documents & chat"])
MAX_BYTES = 30 * 1024 * 1024


def _ingest_job(doc_id: int, path: str) -> None:
    # The background job uses its own DB session. At scale: a Redis queue (RQ/Celery/Arq) worker.
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc:
            ingest_document(db, doc, Path(path))


@router.post("/documents", response_model=DocumentOut, status_code=202)
async def upload_document(background: BackgroundTasks, file: UploadFile = File(...),
                          title: str = Form(""), machine_type: str = Form("general"),
                          db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Only {sorted(ALLOWED_EXT)} files allowed")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large (max 30MB)")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(400, "Not a valid PDF")
    up = Path(get_settings().upload_dir)
    up.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename or "file")[:100]
    path = up / f"{uuid.uuid4().hex}_{safe}"
    path.write_bytes(data)
    doc = Document(title=title or Path(safe).stem, filename=safe,
                   machine_type=re.sub(r"[^a-z0-9_]", "_", machine_type.lower()) or "general",
                   uploaded_by=admin.id)
    db.add(doc)
    db.flush()
    audit(db, admin, "document_uploaded", doc_id=doc.id, filename=safe)
    db.commit()
    background.add_task(_ingest_job, doc.id, str(path))
    return doc


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.execute(select(Document).order_by(Document.created_at.desc())).scalars().all()


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    db.delete(doc)
    audit(db, admin, "document_deleted", doc_id=doc_id)
    db.commit()
    invalidate_cache()


@router.post("/chat")
def chat(body: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    machine_type = None
    if body.machine_id:
        m = db.get(Machine, body.machine_id)
        if not m:
            raise HTTPException(404, "Machine not found")
        machine_type = m.type
    res = answer_question(db, body.question, machine_type)
    audit(db, user, "chat", question=body.question[:300], refused=res["refused"], mode=res["mode"],
          citations=[c["chunk_id"] for c in res["citations"]])
    db.commit()
    return res
