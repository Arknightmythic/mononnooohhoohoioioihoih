# [adapters/instagram.py]
import re
import logging
import json
from config import INSTAGRAM_PAGE_ACCESS_TOKEN, INSTAGRAM_CHATBOT_ID
from adapters.utils import split_text_smartly, make_meta_request, API_VERSION

logger = logging.getLogger("instagram")

INSTAGRAM_SUFFIX = '@instagram.com'
BASE_URL = f"https://graph.instagram.com/{API_VERSION}/{INSTAGRAM_CHATBOT_ID}/messages"

def _convert_markdown_for_instagram(text: str) -> str:
    """
    Instagram API treats messages as plain text. 
    We convert standard Markdown to common plain-text emphasis conventions 
    to match the style used in the WhatsApp adapter.
    """
    # Convert bold: **text** -> *text*
    text = re.sub(r'\*\*(.*?)\*\*', r'*\1*', text)
    # Convert strikethrough: ~~text~~ -> ~text~
    text = re.sub(r'~~(.*?)~~', r'~\1~', text)
    return text

def _clean_user_id(user_id: str) -> str:
    return user_id.replace(INSTAGRAM_SUFFIX, '').strip()

def _check_creds() -> bool:
    return bool(INSTAGRAM_PAGE_ACCESS_TOKEN and INSTAGRAM_CHATBOT_ID)

def send_typing_indicator(user_id: str) -> dict:
    if not _check_creds(): return {"sent": False}
    
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": _clean_user_id(user_id)},
        "sender_action": "typing_on"
    }
    return make_meta_request("POST", BASE_URL, INSTAGRAM_PAGE_ACCESS_TOKEN, payload)

def stop_typing_indicator(user_id: str) -> dict:
    if not _check_creds(): return {"sent": False}

    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": _clean_user_id(user_id)},
        "sender_action": "typing_off"
    }
    return make_meta_request("POST", BASE_URL, INSTAGRAM_PAGE_ACCESS_TOKEN, payload)

def send_reply(user_id: str, text: str) -> dict:
    if not _check_creds(): return {"sent": False, "reason": "missing credentials"}

    clean_id = _clean_user_id(user_id)
    stop_typing_indicator(clean_id)

    # Convert Markdown to Instagram-friendly text
    text = _convert_markdown_for_instagram(text)

    # Use shared utility
    chunks = split_text_smartly(text, max_length=1000)
    
    results = []
    for chunk in chunks:
        result = _send_single_message(clean_id, chunk)
        results.append(result)
        if not result.get("sent"):
            break

    all_sent = all(r.get("sent") for r in results)
    return {"sent": all_sent, "chunks": len(chunks), "results": results}

def _send_single_message(user_id: str, text: str) -> dict:
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": user_id},
        "message": {"text": text}
    }
    return make_meta_request("POST", BASE_URL, INSTAGRAM_PAGE_ACCESS_TOKEN, payload)

def send_feedback_quick_replies(user_id: str, answer_id: int = None) -> dict:
    if not _check_creds(): return {"sent": False, "reason": "missing credentials"}

    good_payload = "good" if answer_id is None else f"good-{answer_id}"
    bad_payload = "bad" if answer_id is None else f"bad-{answer_id}"

    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": _clean_user_id(user_id)},
        "message": {
            "text": "Apakah jawaban ini membantu?",
            "quick_replies": [
                {"content_type": "text", "title": "Yes", "payload": good_payload},
                {"content_type": "text", "title": "No", "payload": bad_payload}
            ]
        }
    }
    return make_meta_request("POST", BASE_URL, INSTAGRAM_PAGE_ACCESS_TOKEN, payload)


def start_typing_loop(user_id: str):
    """
    Backwards compatibility wrapper.
    In the previous version, this started a loop, but for now, 
    we will just trigger the typing indicator once.
    """
    send_typing_indicator(user_id)