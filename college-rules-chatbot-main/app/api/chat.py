import logging
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, Text, DateTime
from app.schemas.chat import ChatRequest, ChatResponse
from app.dependencies import ChatDeps, get_db
from app.retrieval.retriever import retrieve_rules
from app.generation.prompt_builder import SYSTEM_PROMPT, BROAD_SYSTEM_PROMPT, build_user_prompt, build_broad_prompt
from app.generation.llm_client import ollama_chat
from app.generation.response_parser import parse_llm_response
import httpx
from app.config import OLLAMA_URL, OLLAMA_MODEL
from app.db.session import Base, engine

router = APIRouter()
logger = logging.getLogger(__name__)

# =====================================================================
# SAFE PROD-GRADE PERSISTENCE OVERLAY
# =====================================================================
class LocalHistoryStorage(Base):
    __tablename__ = "internal_chat_history_logs"
    id = Column(Integer, primary_key=True, index=True)
    sender = Column(String, nullable=False)
    text = Column(Text, nullable=False)
    rule_number = Column(String, nullable=True)
    source_document = Column(String, nullable=True)
    quoted_rule = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

class FrontendHistoryResponse(BaseModel):
    sender: str
    text: str
    rule: Optional[str] = None
    source: Optional[str] = None
    quoted: Optional[str] = None
    time: str

# =====================================================================
# QUERY REWRITE ENGINE CONFIG
# =====================================================================
REWRITE_SYSTEM_PROMPT = (
    "You are a search query optimizer for NIT Calicut B.Tech regulations. "
    "Given a student question, rewrite it as a SHORT keyword phrase of 5 to 10 words "
    "that matches the language used in official academic regulation documents. "
    "Use formal terms like: semester, project, internship, elective, credits, grade, attendance, condonation, re-examination, discontinuation. "
    "Output ONLY the keyword phrase, nothing else. No full sentences. No punctuation.\n\n"
    "Examples:\n"
    "Student: can i skip classes if im sick?\n"
    "Rewrite: attendance condonation medical grounds\n\n"
    "Student: what happens if i fail a subject?\n"
    "Rewrite: F grade course repeat re-examination REX\n\n"
    "Student: how many backlogs can i have to go to final year?\n"
    "Rewrite: core courses completion final year registration\n\n"
    "Student: what should I do regarding electives if I get an internship in final semester?\n"
    "Rewrite: 8th semester internship project elective substitution\n\n"
    "Student: can i do my 8th semester project outside college?\n"
    "Rewrite: 8th semester project internship industry outside institute\n\n"
    "Student: what is the minimum attendance required?\n"
    "Rewrite: minimum attendance percentage requirement course\n\n"
    "Student: how long can I take a break from college?\n"
    "Rewrite: temporary discontinuation maximum duration semesters"
)

# =====================================================================
# BROAD QUESTION DETECTION
# =====================================================================
BROAD_QUESTION_TRIGGERS = [
    "what are the", "tell me about", "explain", "rules about",
    "rules for", "rules on", "regulations for", "regulations about",
    "what is the procedure", "overview of", "summarize", "summary of",
]

def _is_broad_question(question: str) -> bool:
    q = question.lower()
    return any(trigger in q for trigger in BROAD_QUESTION_TRIGGERS)


async def rewrite_query(question: str) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
            {"role": "user", "content": f"Student: {question}\nRewrite:"},
        ],
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 20},
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(OLLAMA_URL, json=payload)
            data = response.json()
            rewritten = data["message"]["content"].strip()
            if len(rewritten.split()) > 15:
                logger.warning(f"Query rewrite too long ({len(rewritten.split())} words), using original")
                return question
            logger.info(f"Rewritten query: '{rewritten}'")
            return rewritten
    except Exception as e:
        logger.warning(f"Query rewrite failed: {e} — using original query", exc_info=True)
        return question

# =====================================================================
# COMPONENT ROUTINGS
# =====================================================================
@router.get("/chat/history", response_model=List[FrontendHistoryResponse])
def get_historical_records(db=Depends(get_db)):
    logs = db.query(LocalHistoryStorage).order_by(LocalHistoryStorage.created_at.asc()).all()
    return [
        FrontendHistoryResponse(
            sender=log.sender,
            text=log.text,
            rule=log.rule_number,
            source=log.source_document,
            quoted=log.quoted_rule,
            time=log.created_at.strftime("%I:%M:%S %p")
        ) for log in logs
    ]

@router.delete("/chat/history")
def clear_historical_records(db=Depends(get_db)):
    db.query(LocalHistoryStorage).delete()
    db.commit()
    return {"status": "success", "message": "History cleared successfully"}

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, deps: ChatDeps = Depends(ChatDeps), db=Depends(get_db)):
    logger.info(f"Question: {request.question}")

    # A) Persist the user's inquiry message instantly
    user_log = LocalHistoryStorage(sender="user", text=request.question)
    db.add(user_log)
    db.commit()

    # 1. Rewrite query to short keyword phrase for better embedding match
    rewritten_query = await rewrite_query(request.question)

    # 2. Retrieve relevant rules
    rules = retrieve_rules(
        query=rewritten_query,
        embedder=deps.embedder,
        collection=deps.collection,
        original_query=request.question,
    )
    logger.info(f"Retrieved {len(rules)} rules")

    # 3. Build prompt — use broad prompt for overview questions, standard for specific ones
    is_broad = _is_broad_question(request.question)
    if is_broad:
        logger.info("Broad question detected — using broad prompt")
        user_prompt = build_broad_prompt(request.question, rules)
    else:
        user_prompt = build_user_prompt(request.question, rules)

    # 4. Call Ollama
    system = BROAD_SYSTEM_PROMPT if is_broad else SYSTEM_PROMPT
    raw_response = await ollama_chat(system, user_prompt)
    logger.info(f"LLM raw response: {raw_response[:200]}")

    # 5. Parse response
    response = parse_llm_response(raw_response)

    # B) Persist the parsed LLM system result safely
    bot_log = LocalHistoryStorage(
        sender="bot",
        text=response.answer,
        rule_number=response.rule_number,
        source_document=response.source_document,
        quoted_rule=response.quoted_rule
    )
    db.add(bot_log)
    db.commit()

    return response