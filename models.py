from typing import Optional, Dict, Any
from pydantic import BaseModel


class IncomingMessage(BaseModel):
    platform_unique_id: str
    query: str
    conversation_id: Optional[str] = None
    platform: Optional[str] = "generic"
    metadata: Optional[Dict[str, Any]] = None


class ChatbotResponse(BaseModel):
    success: bool
    answer: Optional[str] = None
    conversation_id: Optional[str] = None
    raw: Optional[Dict[str, Any]] = None


class OutgoingMessage(BaseModel):
    recipient_id: str
    message: str
    subject: Optional[str] = None
    conversation_id: Optional[str] = None
    thread_key: Optional[str] = None