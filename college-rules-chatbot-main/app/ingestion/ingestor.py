import uuid
import logging
from sqlalchemy.orm import Session

from app.db.crud import create_rule, create_document
from app.retrieval.conflict_resolver import resolve_conflicts
from app.ingestion.embedder import RuleEmbedder
from app.ingestion.rule_parser import parse_rules
from app.ingestion.pdf_extractor import extract_text_with_layout

logger = logging.getLogger(__name__)


def _normalize(text: str) -> str:
    """Lowercase + collapse whitespace — used only for deduplication."""
    return " ".join(text.lower().split())


async def ingest_pdf(
    pdf_path: str,
    document_name: str,
    effective_date: str,
    version: str,
    db: Session,
    chroma_collection
) -> dict:
    """
    Full ingestion pipeline:
      1. Extract text from PDF
      2. Parse into rule chunks
      3. Save Document record to SQL
      4. For each rule: save to SQL, embed, queue for ChromaDB
      5. Batch upsert into ChromaDB
      6. Run conflict/superseding resolution

    Returns a summary dict with counts.
    """

    # ------------------------------------------------------------------ #
    # 1. Extract
    # ------------------------------------------------------------------ #
    logger.info(f"Extracting text from: {pdf_path}")
    pages = extract_text_with_layout(pdf_path)
    logger.info(f"Extracted {len(pages)} pages")

    # ------------------------------------------------------------------ #
    # 2. Parse rules
    # ------------------------------------------------------------------ #
    rule_chunks = parse_rules(pages)
    logger.info(f"Parsed {len(rule_chunks)} raw rule chunks")

    if not rule_chunks:
        logger.warning("No rule chunks found — check rule_parser patterns against your PDF")
        return {"document_id": None, "rules_ingested": 0, "rules_skipped": 0}

    # ------------------------------------------------------------------ #
    # 3. Save Document record to SQL
    # ------------------------------------------------------------------ #
    doc = create_document(
        db=db,
        filename=document_name,
        version=version,
        effective_date=effective_date,
    )
    logger.info(f"Created document record: id={doc.id}, name={document_name}")

    # ------------------------------------------------------------------ #
    # 4. Process each rule chunk
    # ------------------------------------------------------------------ #
    embedder = RuleEmbedder()

    seen_texts: set[str] = set()          # dedup by normalized text

    chroma_ids:       list[str]   = []
    chroma_docs:      list[str]   = []    # exact original text — used as quoted_rule
    chroma_metas:     list[dict]  = []
    chroma_embeddings: list[list] = []

    rules_ingested = 0
    rules_skipped  = 0

    for chunk in rule_chunks:

        exact_text  = chunk["exact_text"]
        rule_number = chunk["rule_number"]
        rule_title  = chunk.get("rule_title", "")

        # -- Skip junk / too-short chunks --
        if len(exact_text.strip()) < 30:
            logger.debug(f"Skipping short chunk for {rule_number}: '{exact_text[:50]}'")
            rules_skipped += 1
            continue

        # -- Dedup: skip if we already have identical text --
        text_key = _normalize(exact_text)
        if text_key in seen_texts:
            logger.debug(f"Skipping duplicate text for {rule_number}")
            rules_skipped += 1
            continue
        seen_texts.add(text_key)

        # -- Save rule to SQL (get back an id) --
        rule = create_rule(
            db=db,
            document_id=doc.id,
            rule_number=rule_number,
            rule_title=rule_title,
            exact_text=exact_text,
        )

        # -- Build chunk_id (deterministic prefix + small random suffix) --
        chunk_id = f"doc{doc.id}_rule{rule.id}_{uuid.uuid4().hex[:8]}"

        # -- Update SQL rule with chunk_id so conflict resolver can find it --
        rule.chunk_id = chunk_id
        db.commit()

        # -- Build embedding text: rule number + title + body --
        # Rule number and title are prepended so semantic search
        # finds rules even when the query mentions the rule number directly.
        embed_text = (
            f"Rule Number: {rule_number}\n"
            f"Title: {rule_title}\n"
            f"Text: {exact_text}"
        ).strip()

        embedding = embedder.embed(embed_text)

        # -- Queue for ChromaDB --
        chroma_ids.append(chunk_id)
        chroma_docs.append(exact_text)        # ← original text, NOT normalized
        chroma_metas.append({
            "rule_number":   rule_number,
            "rule_title":    rule_title,
            "document_name": document_name,
            "effective_date": effective_date if effective_date else "",
            "version":       version if version else "",
            "db_rule_id":    rule.id,
            "chunk_id":      chunk_id,
            "is_superseded": False,
        })
        chroma_embeddings.append(embedding)

        rules_ingested += 1
        logger.debug(f"Queued {rule_number} (db_rule_id={rule.id})")

    # ------------------------------------------------------------------ #
    # 5. Batch upsert into ChromaDB
    # ------------------------------------------------------------------ #
    if chroma_ids:
        logger.info(f"Upserting {len(chroma_ids)} vectors into ChromaDB")
        chroma_collection.upsert(
            ids=chroma_ids,
            documents=chroma_docs,
            metadatas=chroma_metas,
            embeddings=chroma_embeddings,
        )
        logger.info("ChromaDB upsert complete")
    else:
        logger.warning("Nothing to upsert into ChromaDB — all chunks were skipped")

    # ------------------------------------------------------------------ #
    # 6. Conflict / superseding resolution
    # ------------------------------------------------------------------ #
    resolve_conflicts(db, chroma_collection, doc.id)
    logger.info("Conflict resolution complete")

    summary = {
        "document_id":     doc.id,
        "document_name":   document_name,
        "rules_ingested":  rules_ingested,
        "rules_skipped":   rules_skipped,
    }
    logger.info(f"Ingestion summary: {summary}")
    return summary