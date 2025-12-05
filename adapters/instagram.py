import requests
import logging
import threading
import json
from config import INSTAGRAM_PAGE_ACCESS_TOKEN, INSTAGRAM_CHATBOT_ID

logger = logging.getLogger("instagram")

def send_typing_indicator(user_id: str) -> dict:
    if not INSTAGRAM_PAGE_ACCESS_TOKEN or not INSTAGRAM_CHATBOT_ID:
        return {"sent": False}

    url = f"https://graph.instagram.com/v24.0/{INSTAGRAM_CHATBOT_ID}/messages"
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": user_id.replace('@instagram.com', '')},
        "sender_action": "typing_on"
    }
    headers = {
        "Authorization": f"Bearer {INSTAGRAM_PAGE_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        logger.debug(f"Instagram typing indicator: {r.status_code}")
        return {"sent": r.ok}
    except Exception as e:
        logger.error(f"Instagram typing indicator failed: {e}")
        return {"sent": False}


def stop_typing_indicator(user_id: str) -> dict:
    if not INSTAGRAM_PAGE_ACCESS_TOKEN or not INSTAGRAM_CHATBOT_ID:
        return {"sent": False}

    clean_user_id = user_id.replace('@instagram.com', '').strip()

    # Send typing_off to turn off indicator immediately
    url = f"https://graph.instagram.com/v24.0/{INSTAGRAM_CHATBOT_ID}/messages"
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": clean_user_id},
        "sender_action": "typing_off"
    }
    headers = {
        "Authorization": f"Bearer {INSTAGRAM_PAGE_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        logger.debug(f"Instagram typing_off: {r.status_code}")
        logger.info(f"🛑 Stopped typing indicator for Instagram {clean_user_id}")
        return {"sent": r.ok}
    except Exception as e:
        logger.error(f"Instagram typing_off failed: {e}")
        return {"sent": False}


def start_typing_loop(user_id: str):
    clean_user_id = user_id.replace('@instagram.com', '').strip()
    
    # Send ONE typing indicator immediately
    result = send_typing_indicator(clean_user_id)
    if result.get("sent"):
        logger.info(f"Started typing indicator for Instagram {clean_user_id}")
    else:
        logger.warning(f"Failed to start typing indicator for {clean_user_id}")


def send_reply(user_id: str, text: str) -> dict:
    if not INSTAGRAM_PAGE_ACCESS_TOKEN or not INSTAGRAM_CHATBOT_ID:
        logger.warning("Instagram credentials missing")
        return {"sent": False, "reason": "missing credentials"}

    # Clean user_id
    clean_user_id = user_id.replace('@instagram.com', '').strip()

    # STOP TYPING INDICATOR BEFORE SENDING MESSAGE
    stop_typing_indicator(clean_user_id)

    # Log for debugging
    logger.info(f"Instagram send_reply: user_id={clean_user_id}, text_length={len(text)}")

    # Instagram limit: 1000 characters per message
    MAX_LENGTH = 1000

    # Split message if too long
    if len(text) > MAX_LENGTH:
        logger.info(f"Message too long ({len(text)} chars), splitting into chunks")
        chunks = []
        while text:
            if len(text) <= MAX_LENGTH:
                chunks.append(text)
                break

            split_at = MAX_LENGTH
            last_newline = text[:MAX_LENGTH].rfind('\n')
            if last_newline > MAX_LENGTH * 0.7:
                split_at = last_newline + 1
            else:
                last_space = text[:MAX_LENGTH].rfind(' ')
                if last_space > MAX_LENGTH * 0.7:
                    split_at = last_space + 1

            chunks.append(text[:split_at].strip())
            text = text[split_at:].strip()

        results = []
        for i, chunk in enumerate(chunks):
            logger.info(f"Sending chunk {i+1}/{len(chunks)}")
            result = _send_single_message(clean_user_id, chunk)
            results.append(result)
            if not result.get("sent"):
                logger.error(f"Failed to send chunk {i+1}/{len(chunks)}")
                break

        all_sent = all(r.get("sent") for r in results)
        return {"sent": all_sent, "chunks": len(chunks), "results": results}

    else:
        return _send_single_message(clean_user_id, text)


def _send_single_message(user_id: str, text: str) -> dict:
    url = f"https://graph.instagram.com/v24.0/{INSTAGRAM_CHATBOT_ID}/messages"
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": user_id},
        "message": {"text": text}
    }
    headers = {
        "Authorization": f"Bearer {INSTAGRAM_PAGE_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        logger.info(f"Instagram reply -> {r.status_code} {r.text}")
        return {"sent": r.ok, "status_code": r.status_code, "response": r.text}
    except Exception as e:
        logger.exception(f"Instagram send failed: {e}")
        return {"sent": False, "error": str(e)}


def send_feedback_buttons(user_id: str) -> dict:
    if not INSTAGRAM_PAGE_ACCESS_TOKEN or not INSTAGRAM_CHATBOT_ID:
        logger.warning("Instagram credentials missing")
        return {"sent": False, "reason": "missing credentials"}

    clean_user_id = user_id.replace('@instagram.com', '').strip()
    # Use Facebook Graph API endpoint!
    url = f"https://graph.instagram.com/v24.0/{INSTAGRAM_CHATBOT_ID}/messages"
    payload = {
        "recipient": {
            "id": clean_user_id
        },
        "message": {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Apakah ini menjawaban pertanyaan anda?",
                    "buttons": [
                        {
                            "type": "postback",
                            "title": "Ya",
                            "payload": json.dumps({"feedback": "good"})
                        },
                        {
                            "type": "postback",
                            "title": "Tidak",
                            "payload": json.dumps({"feedback": "bad"})
                        }
                    ]
                }
            }
        }
    }
    headers = {
        "Authorization": f"Bearer {INSTAGRAM_PAGE_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    logger.info(f"Instagram button template payload: {json.dumps(payload, indent=2)}")

    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        logger.info(f"Instagram feedback buttons response: {r.status_code} {r.text}")
        return {"sent": r.ok, "status_code": r.status_code, "response": r.text}
    except Exception as e:
        logger.exception(f"Instagram send feedback buttons failed: {e}")
        return {"sent": False, "error": str(e)}


def send_feedback_quick_replies(user_id: str) -> dict:
    if not INSTAGRAM_PAGE_ACCESS_TOKEN or not INSTAGRAM_CHATBOT_ID:
        logger.warning("Instagram credentials missing")
        return {"sent": False, "reason": "missing credentials"}

    clean_user_id = user_id.replace('@instagram.com', '').strip()
    url = f"https://graph.instagram.com/v24.0/{INSTAGRAM_CHATBOT_ID}/messages"
    payload = {
        "messaging_product": "instagram",
        "recipient": {"id": clean_user_id},
        "message": {
            "text": "Apakah jawaban ini membantu?",
            "quick_replies": [
                {
                    "content_type": "text",
                    "title": "Yes",
                    "payload": "good"  
                },
                {
                    "content_type": "text",
                    "title": "No",
                    "payload": "bad"  
                }
            ]
        }
    }
    headers = {
        "Authorization": f"Bearer {INSTAGRAM_PAGE_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        logger.info(f"Instagram feedback quick replies -> {r.status_code} {r.text}")
        return {"sent": r.ok, "status_code": r.status_code, "response": r.text}
    except Exception as e:
        logger.exception(f"Instagram send feedback quick replies failed: {e}")
        return {"sent": False, "error": str(e)}