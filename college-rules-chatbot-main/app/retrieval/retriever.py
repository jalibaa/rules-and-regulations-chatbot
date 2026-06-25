import logging
from app.ingestion.embedder import RuleEmbedder
from app.config import TOP_K, SIMILARITY_THRESHOLD

logger = logging.getLogger(__name__)


def keyword_search(query: str, collection, top_k: int = TOP_K) -> list[dict]:
    """Fallback: filter all docs by keyword overlap with query."""
    words = [w.lower() for w in query.split() if len(w) > 3]
    
    if not words:
        return []

    all_results = collection.get(include=["documents", "metadatas"])

    matches = []
    for i, doc in enumerate(all_results["documents"]):
        meta = all_results["metadatas"][i]
        if meta.get("is_superseded"):
            continue
        doc_lower = doc.lower()
        score = sum(1 for w in words if w in doc_lower)
        if score > 0:
            matches.append({
                "exact_text": doc,
                "similarity": score / len(words),
                **meta
            })

    matches.sort(key=lambda x: x["similarity"], reverse=True)
    return matches[:top_k]


def retrieve_rules(
    query: str,
    embedder: RuleEmbedder,
    collection,
    top_k: int = TOP_K,
    include_superseded: bool = False,
    original_query: str = None,
) -> list[dict]:

    # --- Semantic search ---
    query_embedding = embedder.embed(query)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k * 3,
        include=["documents", "metadatas", "distances"],
    )

    rules = []
    for i, doc in enumerate(results["documents"][0]):
        meta = results["metadatas"][0][i]

        if not include_superseded and meta.get("is_superseded") == True:
            continue

        similarity = 1 - results["distances"][0][i]

        if similarity < SIMILARITY_THRESHOLD:
            continue

        rules.append({
            "exact_text": doc,
            "similarity": similarity,
            **meta,
        })

    rules.sort(key=lambda x: x["similarity"], reverse=True)

    # Deduplicate
    seen: set[str] = set()
    final: list[dict] = []

    for r in rules:
        key = r.get("rule_number", "") + r["exact_text"][:80]
        if key in seen:
            continue
        seen.add(key)
        final.append(r)
        if len(final) >= top_k:
            break

    # --- Keyword fallback if semantic returned nothing ---
    if not final:
        fallback_query = original_query if original_query else query
        logger.info("Semantic search returned 0 results — falling back to keyword search")
        final = keyword_search(fallback_query, collection, top_k)

    logger.info(f"Total rules retrieved: {len(final)}")
    return final