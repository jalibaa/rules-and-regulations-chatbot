from functools import lru_cache
import os
from fastapi import Depends
from sqlalchemy.orm import Session
import chromadb

from app.db.session import SessionLocal
from app.ingestion.embedder import RuleEmbedder
from app.config import CHROMA_PATH


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@lru_cache()
def get_embedder() -> RuleEmbedder:
    return RuleEmbedder()


@lru_cache()
def get_chroma_collection():
    os.makedirs(CHROMA_PATH, exist_ok=True)
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    return client.get_or_create_collection(name="college_rules")


class ChatDeps:
    def __init__(
        self,
        db: Session = Depends(get_db),
        embedder: RuleEmbedder = Depends(get_embedder),
        collection=Depends(get_chroma_collection),
    ):
        self.db = db
        self.embedder = embedder
        self.collection = collection