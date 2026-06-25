# db/crud.py — correct version
from datetime import date
from sqlalchemy.orm import Session
from app.db.models import Document, Rule


def create_document(
    db: Session,
    filename: str,
    version: str = None,
    effective_date: str = None,
):
    parsed_date = None
    if effective_date:
        try:
            parsed_date = date.fromisoformat(effective_date)  # expects "YYYY-MM-DD"
        except ValueError:
            parsed_date = None

    doc = Document(
        filename=filename,
        version=version,
        effective_date=parsed_date,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def create_rule(
    db: Session,
    document_id: int,
    rule_number: str,
    rule_title: str,
    exact_text: str,
):
    rule = Rule(
        document_id=document_id,
        rule_number=rule_number,
        rule_title=rule_title,
        exact_text=exact_text,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule
