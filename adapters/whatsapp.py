# [adapters/whatsapp.py]
import re
import logging
from config import WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID
from adapters.utils import split_text_smartly, make_meta_request, API_VERSION

logger = logging.getLogger("whatsapp")

BASE_URL = f"https://graph.facebook.com/{API_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages"

def _convert_markdown_to_whatsapp(text: str) -> str:
    # Convert bold: **text** -> *text*
    text = re.sub(r'\*\*(.*?)\*\*', r'*\1*', text)
    # Convert strikethrough: ~~text~~ -> ~text~
    text = re.sub(r'~~(.*?)~~', r'~\1~', text)
    return text

def mark_as_read(message_id: str) -> dict:
    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        return {"success": False, "error": "credentials_missing"}

    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator":{
            "type": "text"
        }
    }
    return make_meta_request("POST", BASE_URL, WHATSAPP_ACCESS_TOKEN, payload)

def send_reply(phone: str, text: str) -> dict:
    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        return {"sent": False, "reason": "missing credentials"}

    phone = phone.strip()
    text = _convert_markdown_to_whatsapp(text)
    
    # Use shared utility
    chunks = split_text_smartly(text, max_length=4096)
    results = []

    for chunk in chunks:
        result = _send_single_message(phone, chunk)
        results.append(result)
        if not result.get("sent"):
            return {"sent": False, "chunks": len(chunks), "results": results}

    return {"sent": True, "chunks": len(chunks), "results": results}

def _send_single_message(phone: str, text: str) -> dict:
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "text",
        "text": {"body": text}
    }
    return make_meta_request("POST", BASE_URL, WHATSAPP_ACCESS_TOKEN, payload)

def send_feedback_quick_replies(phone: str, answer_id: int) -> dict:
    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        return {"sent": False, "reason": "missing credentials"}

    payload = {
        "messaging_product": "whatsapp",
        "to": phone.strip(),
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": "Apakah jawaban ini membantu?"},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": f"feedback_good-{answer_id}", "title": "Ya"}},
                    {"type": "reply", "reply": {"id": f"feedback_bad-{answer_id}", "title": "Tidak"}}
                ]
            }
        }
    }
    return make_meta_request("POST", BASE_URL, WHATSAPP_ACCESS_TOKEN, payload)