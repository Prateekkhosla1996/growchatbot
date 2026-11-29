"""Phase 7: API schemas."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

MAX_MESSAGE_CHARS = 500


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_CHARS)


class ChatResponse(BaseModel):
    answer: str
    source_url: Optional[str] = None
    last_updated: Optional[str] = None
    type: Literal["answer", "refusal", "not_found", "pii_blocked", "clarify"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    chunks_indexed: int
    llm_configured: bool
