# db/models.py — correct version
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Date, ForeignKey
from datetime import datetime
from app.db.session import Base


class Document(Base):
    __tablename__ = "documents"

    id             = Column(Integer, primary_key=True, index=True)
    filename       = Column(String, nullable=False)
    file_hash = Column(String, nullable=True, unique=True)
    version        = Column(String, nullable=True)
    effective_date = Column(Date, nullable=True)        # Date, not String
    uploaded_at    = Column(DateTime, default=datetime.utcnow)
    is_active      = Column(Boolean, default=True)      # needed by documents.py


class Rule(Base):
    __tablename__ = "rules"

    id            = Column(Integer, primary_key=True, index=True)
    document_id   = Column(Integer, ForeignKey("documents.id"), nullable=False)
    rule_number   = Column(String, nullable=False)
    rule_title    = Column(String, nullable=True)
    exact_text    = Column(Text, nullable=False)
    chunk_id      = Column(String, nullable=True)
    is_superseded = Column(Boolean, default=False)      # MISSING — conflict resolver crashes
    superseded_by = Column(Integer, ForeignKey("rules.id"), nullable=True)  # MISSING