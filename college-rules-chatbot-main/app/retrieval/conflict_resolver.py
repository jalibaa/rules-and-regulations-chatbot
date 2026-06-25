# conflict_resolver.py — fixed (add the missing date import guard)
from sqlalchemy.orm import Session
from datetime import date
from app.db.models import Rule, Document


def resolve_conflicts(db: Session, collection, new_document_id: int):

    new_rules = db.query(Rule).filter(
        Rule.document_id == new_document_id
    ).all()

    new_doc = db.query(Document).get(new_document_id)
    new_date = new_doc.effective_date or date.min  # now safe — it's a real date object

    for new_rule in new_rules:
        if not new_rule.rule_number:
            continue

        conflicts = db.query(Rule).filter(
            Rule.rule_number == new_rule.rule_number,
            Rule.id != new_rule.id,
            Rule.is_superseded == False        # this column now exists
        ).all()

        for old_rule in conflicts:
            old_doc = db.query(Document).get(old_rule.document_id)
            old_date = old_doc.effective_date or date.min

            if new_date >= old_date:
                old_rule.is_superseded = True
                old_rule.superseded_by = new_rule.id

                if old_rule.chunk_id:
                    collection.update(
                        ids=[old_rule.chunk_id],
                        metadatas=[{"is_superseded": True}]
                    )

        db.commit()