import hashlib
import shutil
import os
from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, Header
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_chroma_collection
from app.ingestion.ingestor import ingest_pdf
from app.db.models import Document
from app.config import UPLOADS_PATH, ADMIN_API_KEY
from app.schemas.upload import UploadResponse

router = APIRouter()


def verify_admin(x_admin_key: str = Header(...)):
    if x_admin_key != ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid admin key")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


@router.post("/upload-rule", response_model=UploadResponse)
async def upload_rule(
    file: UploadFile = File(...),
    document_name: str = Form(...),
    effective_date: str = Form(...),
    version: str = Form(...),
    db: Session = Depends(get_db),
    _: str = Depends(verify_admin),
):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are accepted.")

    os.makedirs(UPLOADS_PATH, exist_ok=True)
    save_path = os.path.join(UPLOADS_PATH, file.filename)

    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    file_hash = _sha256(save_path)
    existing = db.query(Document).filter(Document.file_hash == file_hash).first()
    if existing:
        os.remove(save_path)
        raise HTTPException(400, "This document has already been uploaded.")

    collection = get_chroma_collection()
    summary = await ingest_pdf(save_path, document_name, effective_date, version, db, collection)

    doc = db.query(Document).filter(Document.id == summary["document_id"]).first()
    doc.file_hash = file_hash
    db.commit()

    return UploadResponse(
        status="success",
        document_id=summary["document_id"],
        document_name=document_name,
        rules_ingested=summary["rules_ingested"],
        rules_skipped=summary["rules_skipped"],
    )