import json
import re
import logging
from app.schemas.chat import ChatResponse

logger = logging.getLogger(__name__)

NO_RULE_RESPONSE = ChatResponse(
    answer="No relevant rule was found in the uploaded regulations.",
    rule_number=None,
    source_document=None,
    quoted_rule=None,
    effective_date=None,
    superseded_info=None,
    additional_rules=[],
)


def _fix_unquoted_values(raw: str) -> str:
    """Fix the most common LLM JSON mistakes — unquoted string values."""

    # Fix unquoted rule numbers: R.15.6 → "R.15.6"
    raw = re.sub(
        r'("rule_number"\s*:\s*)(R\.\d+(?:\.\d+)?)',
        r'\1"\2"',
        raw
    )

    # Fix unquoted source_document values
    raw = re.sub(
        r'("source_document"\s*:\s*)([^"\n\]\[{},][^,\n\]\[{}]*?)(\s*[,}])',
        lambda m: (
            f'{m.group(1)}"{m.group(2).strip()}"{m.group(3)}'
            if m.group(2).strip() not in ("null", "true", "false")
            else m.group(0)
        ),
        raw,
    )

    # Fix unquoted effective_date values
    raw = re.sub(
        r'("effective_date"\s*:\s*)([^"\n\]\[{},][^,\n\]\[{}]*?)(\s*[,}])',
        lambda m: (
            f'{m.group(1)}"{m.group(2).strip()}"{m.group(3)}'
            if m.group(2).strip() not in ("null", "true", "false")
            else m.group(0)
        ),
        raw,
    )

    return raw


def _extract_with_regex(raw: str) -> dict | None:
    """Last-resort: extract fields one by one using regex."""

    def get_field(field: str) -> str | None:
        pattern = rf'"{field}"\s*:\s*(?:"([^"]*?)"|([^,\n\]}}]+))'
        match = re.search(pattern, raw)
        if not match:
            return None
        value = (match.group(1) or match.group(2) or "").strip()
        return None if value in ("null", "") else value

    answer = get_field("answer")
    if not answer:
        return None

    return {
        "answer": answer,
        "rule_number": get_field("rule_number"),
        "source_document": get_field("source_document"),
        "quoted_rule": get_field("quoted_rule"),
        "effective_date": get_field("effective_date"),
        "superseded_info": None,
        "additional_rules": [],
    }


def parse_llm_response(raw: str) -> ChatResponse:

    if not raw or not raw.strip():
        logger.warning("Empty LLM response")
        return NO_RULE_RESPONSE

    # Strip markdown code fences
    cleaned = re.sub(r"```(?:json)?", "", raw).strip()

    # Extract first JSON object
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        logger.warning(f"No JSON found in LLM response: {raw[:300]}")
        return NO_RULE_RESPONSE

    json_str = match.group()

    # Strategy 1: direct parse
    data = None
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError:
        pass

    # Strategy 2: fix unquoted values then parse
    if data is None:
        try:
            fixed = _fix_unquoted_values(json_str)
            data = json.loads(fixed)
        except json.JSONDecodeError as e:
            logger.warning(f"JSON fix attempt failed: {e}")

    # Strategy 3: regex field extraction
    if data is None:
        logger.warning("Falling back to regex field extraction")
        data = _extract_with_regex(raw)

    if data is None:
        logger.error(f"All parse strategies failed. Raw snippet:\n{raw[:300]}")
        return NO_RULE_RESPONSE

    # If LLM explicitly said no rule found
    answer = data.get("answer", "")
    if "no relevant rule" in answer.lower():
        return NO_RULE_RESPONSE

    # If rule_number missing, treat as no rule found
    if not data.get("rule_number"):
        return NO_RULE_RESPONSE

    try:
        return ChatResponse(**data)
    except Exception as e:
        logger.warning(f"ChatResponse build failed: {e} | data: {data}")
        return NO_RULE_RESPONSE