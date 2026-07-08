import logging
import re
from app.ingestion.embedder import RuleEmbedder
from app.config import TOP_K, SIMILARITY_THRESHOLD

logger = logging.getLogger(__name__)

GRADE_LETTERS = {"f", "w", "i", "s"}

QUANTITY_TRIGGERS = [
    "how many", "how much", "minimum", "maximum", "at least",
    "at most", "number of", "how long", "how often", "duration",
    "total",
]

MINIMUM_PHRASE_PATTERN = re.compile(
    r"\bone or more\b|\bat least one\b|\bminimum of one\b",
    re.IGNORECASE,
)

TOTAL_PHRASE_PATTERN = re.compile(
    r"\btotal of\b|\bopportunity to do\b|\bshall have\b.{0,20}\b(two|three|four|five|six|seven|eight|nine|ten)\b|"
    r"\b(two|three|four|five|six|seven|eight|nine|ten)\s+(projects|internships|courses|semesters|attempts|days)\b",
    re.IGNORECASE,
)

NUMBER_PATTERN = re.compile(
    r"\b(\d+%?|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|sixteen|twenty)\b",
    re.IGNORECASE,
)

# Matches semester references in ANY written form found in the source PDF,
# including the hyphenated ordinal style actually used there:
# "8-th semester", "7-th semester" — as well as "8th semester",
# "eighth semester", etc. The hyphen between the digit and "th"/"st"/"nd"/"rd"
# is optional, which is the part the earlier version of this pattern missed.
SEMESTER_PATTERN = re.compile(
    r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|"
    r"[1-8]-?(?:st|nd|rd|th))\s*semester\b",
    re.IGNORECASE,
)

SEMESTER_WORD_TO_NUM = {
    "first": 1, "second": 2, "third": 3, "fourth": 4,
    "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
}


def _resolve_semester_number(matched_word: str):
    """
    Converts any matched semester-ordinal form to its integer value.
    Handles 'eighth' (word), '8th' (digit+suffix), and '8-th' (the
    hyphenated style used in the actual source PDF) uniformly by
    stripping the hyphen before checking, then falling back to reading
    the leading digit directly.
    """
    cleaned = matched_word.lower().replace("-", "")
    if cleaned in SEMESTER_WORD_TO_NUM:
        return SEMESTER_WORD_TO_NUM[cleaned]
    digit_match = re.match(r"(\d)", cleaned)
    if digit_match:
        return int(digit_match.group(1))
    return None


PRIORITY_TERMS = {
    "final":           6,
    "eighth":          6,
    "8th":             6,
    "seventh":         5,
    "7th":             5,
    "sixth":           4,
    "6th":             4,
    "fourth":          4,
    "4th":             4,
    "substitute":      5,
    "substituted":     5,
    "substitution":    5,
    "replace":         5,
    "replaced":        5,
    "condonation":     5,
    "condone":         5,
    "reexamination":   5,
    "rex":             5,
    "makeup":          4,
    "discontinuation": 5,
    "internship":      4,
    "attendance":      4,
    "elective":        4,
    "cgpa":            4,
    "sgpa":            4,
    "registration":    3,
    "enrolment":       3,
    "minor":           4,
    "project":         3,
    "credits":         3,
    "core":            3,
    "grade":           3,
}

SYNONYM_MAP = {
    "final semester":  "eighth semester 8th",
    "last semester":   "eighth semester 8th",
    "pre final":       "seventh semester 7th",
    "second year":     "third fourth semester",
    "first year":      "first second semester",
    "fail":            "f grade failure",
    "failed":          "f grade failure",
    "backlog":         "f grade failure repeat",
    "absent":          "attendance leave",
    "sick":            "medical leave attendance",
    "drop out":        "temporary discontinuation",
    "startup":         "entrepreneurship discontinuation",
    "percentage":      "cgpa grade point",
    "distinction":     "first class distinction cgpa",
}

TOPIC_BONUS_TERMS = [
    "elective", "internship", "attendance", "minor",
    "condonation", "condone", "discontinuation",
    "reexamination", "rex", "substitution", "substituted",
]


def _is_quantity_question(query: str) -> bool:
    q = query.lower()
    return any(trigger in q for trigger in QUANTITY_TRIGGERS)


def _contains_number(text: str) -> bool:
    return bool(NUMBER_PATTERN.search(text))


def _quantity_boost_amount(text: str) -> float:
    if TOTAL_PHRASE_PATTERN.search(text):
        return 0.30
    if MINIMUM_PHRASE_PATTERN.search(text):
        return 0.0
    if _contains_number(text):
        return 0.10
    return 0.0


def _normalize_query(query: str) -> str:
    q = query.lower()
    for phrase, expansion in SYNONYM_MAP.items():
        if phrase in q:
            q = q + " " + expansion
    return q


def _mentioned_semester_numbers(text_lower: str) -> set:
    """Returns the set of every semester number mentioned anywhere in text."""
    numbers = set()
    for match in SEMESTER_PATTERN.finditer(text_lower):
        num = _resolve_semester_number(match.group(1))
        if num is not None:
            numbers.add(num)
    return numbers


def _primary_semester(text_lower: str):
    """
    Returns the FIRST semester number mentioned in the text — used as a
    proxy for which semester a rule is primarily ABOUT, as opposed to
    every semester it happens to mention in passing.
    """
    match = SEMESTER_PATTERN.search(text_lower)
    if not match:
        return None
    return _resolve_semester_number(match.group(1))


def _semester_specificity_bonus(query_lower: str, doc_lower: str) -> float:
    """
    Gives a bonus ONLY when the rule's PRIMARY semester matches the
    specific semester the question is actually asking about. This is
    what distinguishes a 7th-semester rule from an 8th-semester rule
    when the question says "final semester" (== 8th), even when both
    rules discuss the same general topic (e.g. elective/internship
    substitution) and both happen to mention multiple semesters.
    """
    query_semesters = _mentioned_semester_numbers(query_lower)
    if "final semester" in query_lower or "last semester" in query_lower:
        query_semesters.add(8)
    if "pre final" in query_lower or "prefinal" in query_lower:
        query_semesters.add(7)

    if not query_semesters:
        return 0.0

    primary = _primary_semester(doc_lower)
    if primary is not None and primary in query_semesters:
        return 0.25
    return 0.0


def _topic_bonus_amount(query_lower: str, doc_lower: str) -> float:
    bonus = 0.0

    for term in TOPIC_BONUS_TERMS:
        if term in query_lower and term in doc_lower:
            bonus += 0.10

    if ("makeup" in query_lower or "make up" in query_lower) and "make-up" in doc_lower:
        bonus += 0.10

    bonus += _semester_specificity_bonus(query_lower, doc_lower)

    return bonus


def keyword_search(query: str, collection, top_k: int = TOP_K) -> list[dict]:
    normalized = _normalize_query(query)
    raw_tokens = re.findall(r"[a-zA-Z0-9]+", normalized.lower())
    words = [w for w in raw_tokens if len(w) > 3 or w in GRADE_LETTERS]

    if not words:
        return []

    all_results = collection.get(include=["documents", "metadatas"])
    query_lower = query.lower()

    matches = []
    for i, doc in enumerate(all_results["documents"]):
        meta = all_results["metadatas"][i]
        if meta.get("is_superseded"):
            continue

        doc_lower = doc.lower()
        doc_tokens = set(re.findall(r"[a-zA-Z0-9]+", doc_lower))

        total_weight = sum(PRIORITY_TERMS.get(w, len(w)) for w in words)
        if total_weight == 0:
            continue

        score = sum(
            PRIORITY_TERMS.get(w, len(w)) for w in words if w in doc_tokens
        ) / total_weight

        score += _topic_bonus_amount(query_lower, doc_lower)

        if score > 0:
            matches.append({
                "exact_text": doc,
                "similarity": score,
                **meta,
            })

    matches.sort(key=lambda x: x["similarity"], reverse=True)
    logger.info(f"Keyword search returned {len(matches[:top_k])} results")
    return matches[:top_k]


def retrieve_rules(
    query: str,
    embedder: RuleEmbedder,
    collection,
    top_k: int = TOP_K,
    include_superseded: bool = False,
    original_query: str = None,
) -> list[dict]:

    candidate_pool = max(top_k * 5, 25)

    bge_query = f"Represent this sentence for searching relevant passages: {query}"
    query_embedding = embedder.embed(bge_query)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=candidate_pool,
        include=["documents", "metadatas", "distances"],
    )

    semantic_rules = []
    for i, doc in enumerate(results["documents"][0]):
        meta = results["metadatas"][0][i]

        if not include_superseded and meta.get("is_superseded") == True:
            continue

        similarity = 1 - results["distances"][0][i]

        if similarity < SIMILARITY_THRESHOLD:
            continue

        semantic_rules.append({
            "exact_text": doc,
            "similarity": similarity,
            **meta,
        })

    fallback_query = original_query if original_query else query
    keyword_rules = keyword_search(fallback_query, collection, top_k)

    seen: set = set()
    merged: list = []

    for r in semantic_rules:
        key = r.get("rule_number", "") + r["exact_text"][:80]
        if key not in seen:
            seen.add(key)
            merged.append(r)

    for r in keyword_rules:
        key = r.get("rule_number", "") + r["exact_text"][:80]
        if key not in seen:
            r["similarity"] = min(r["similarity"] * 0.6, 0.59)
            seen.add(key)
            merged.append(r)

    check_text = original_query if original_query else query
    query_lower_full = check_text.lower()
    for r in merged:
        bonus = _topic_bonus_amount(query_lower_full, r["exact_text"].lower())
        if bonus:
            r["similarity"] += bonus
            logger.debug(f"Topic bonus +{bonus:.2f} applied to {r.get('rule_number')}")

    if _is_quantity_question(check_text):
        for r in merged:
            boost = _quantity_boost_amount(r["exact_text"])
            if boost:
                r["similarity"] += boost
                logger.debug(f"Quantity boost +{boost} applied to {r.get('rule_number')}")

    merged.sort(key=lambda x: x["similarity"], reverse=True)
    final = merged[:top_k]

    if not final:
        logger.warning("Hybrid search returned 0 results")

    logger.info(f"Total rules retrieved: {len(final)} (semantic: {len(semantic_rules)}, keyword: {len(keyword_rules)})")
    return final