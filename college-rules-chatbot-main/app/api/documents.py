from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_chroma_collection
from app.db.models import Document, Rule
from app.config import ADMIN_API_KEY

router = APIRouter()


def verify_admin(x_admin_key: str = Header(...)):
    if x_admin_key != ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid admin key")


@router.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    return db.query(Document).filter(Document.is_active == True).all()


@router.get("/documents/{doc_id}/rules")
def list_rules(doc_id: int, db: Session = Depends(get_db)):
    return db.query(Rule).filter(Rule.document_id == doc_id).all()


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    collection=Depends(get_chroma_collection),
    _: str = Depends(verify_admin),
):
    doc = db.query(Document).get(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    rules = db.query(Rule).filter(Rule.document_id == doc_id).all()
    for rule in rules:
        rule.is_superseded = True
        if rule.chunk_id:
            collection.update(
                ids=[rule.chunk_id],
                metadatas=[{"is_superseded": True}]
            )

    doc.is_active = False
    db.commit()
    return {"status": "deleted", "document_id": doc_id}