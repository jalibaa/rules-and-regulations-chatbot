import logging
from fastapi import APIRouter, Depends
from app.schemas.chat import ChatRequest, ChatResponse
from app.dependencies import ChatDeps
from app.retrieval.retriever import retrieve_rules
from app.generation.prompt_builder import SYSTEM_PROMPT, build_user_prompt
from app.generation.llm_client import ollama_chat
from app.generation.response_parser import parse_llm_response
import httpx
from app.config import OLLAMA_URL, OLLAMA_MODEL

router = APIRouter()
logger = logging.getLogger(__name__)


async def expand_query(question: str) -> str:
    """Rewrite casual student question into formal regulatory language."""
    prompt = (
        "Rewrite this student question in one sentence using formal college regulation terms. "
        "Return only the rewritten query, nothing else.\n\n"
        f"Student question: {question}"
    )
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 50},
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(OLLAMA_URL, json=payload)
            data = response.json()
            expanded = data["message"]["content"].strip()
            logger.info(f"Expanded query: {expanded}")
            return expanded
    except Exception:
        return question


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, deps: ChatDeps = Depends(ChatDeps)):

    logger.info(f"Question: {request.question}")

    # 1. Expand query to formal language
    expanded_query = await expand_query(request.question)

    # 2. Retrieve relevant rules using expanded query
    rules = retrieve_rules(
        query=expanded_query,
        embedder=deps.embedder,
        collection=deps.collection,
        original_query=request.question,
    )
    logger.info(f"Retrieved {len(rules)} rules")

    # 3. Build prompt
    user_prompt = build_user_prompt(request.question, rules)

    # 4. Call Ollama
    raw_response = await ollama_chat(SYSTEM_PROMPT, user_prompt)
    logger.info(f"LLM raw response: {raw_response[:200]}")

    # 5. Parse response
    response = parse_llm_response(raw_response)

    return response