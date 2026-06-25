# schemas/chat.py — add this at the top
from pydantic import BaseModel, Field
from typing import Optional

class ChatRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)

class SupersededInfo(BaseModel):
    current_rule: dict
    old_rule: dict

class AdditionalRule(BaseModel):
    rule_number: Optional[str] = None
    source_document: Optional[str] = None
    quoted_rule: str

class ChatResponse(BaseModel):
    answer: str
    rule_number: Optional[str] = None
    source_document: Optional[str] = None
    quoted_rule: Optional[str] = None
    effective_date: Optional[str] = None
    superseded_info: Optional[SupersededInfo] = None
    additional_rules: list[AdditionalRule] = []