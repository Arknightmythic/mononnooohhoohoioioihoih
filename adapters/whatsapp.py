import requests
import logging
import threading
import json
from config import WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID

logger = logging.getLogger("whatsapp")


def mark_as_read(message_id: str) -> dict:
    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        logger.warning("WhatsApp credentials not configured")
        return {"success": False, "error": "credentials_missing"}

    url = f"https://graph.facebook.com/v24.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator": {
            "type": "text"
        }
    }
    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        response.raise_for_status()
        logger.info(f"✅ Marked as read: {message_id}")
        return {"success": True, "data": response.json()}
    except Exception as e:
        logger.error(f"❌ Mark as read failed: {e}")
        return {"success": False, "error": str(e)}

def send_reply(phone: str, text: str) -> dict:
    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        logger.warning("WhatsApp credentials missing")
        return {"sent": False, "reason": "missing credentials"}

    phone = phone.strip()

    MAX_LENGTH = 4096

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
            logger.info(f"Sending WhatsApp chunk {i+1}/{len(chunks)}")
            result = _send_single_message(phone, chunk)
            results.append(result)
            if not result.get("sent"):
                logger.error(f"Failed to send WhatsApp chunk {i+1}/{len(chunks)}")
                break

        all_sent = all(r.get("sent") for r in results)
        return {"sent": all_sent, "chunks": len(chunks), "results": results}

    else:
        return _send_single_message(phone, text)


def _send_single_message(phone: str, text: str) -> dict:
    url = f"https://graph.facebook.com/v24.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "text",
        "text": {"body": text}
    }
    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        return {"sent": r.ok, "status_code": r.status_code, "response": r.text}
    except Exception as e:
        logger.exception(f"WhatsApp send failed: {e}")
        return {"sent": False, "error": str(e)}


def send_feedback_quick_replies(phone: str, answer_id: int) -> dict:
    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        logger.warning("WhatsApp credentials missing")
        return {"sent": False, "reason": "missing credentials"}

    phone = phone.strip()
    url = f"https://graph.facebook.com/v24.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    
    # Use interactive buttons with quick reply format
    feedback_good_string = "feedback_good-" + str(answer_id)
    feedback_bad_string = "feedback_bad-" + str(answer_id)

    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": "Apakah jawaban ini membantu?"},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {
                            "id": feedback_good_string,
                            "title": "Ya"
                        }
                    },
                    {
                        "type": "reply",
                        "reply": {
                            "id": feedback_bad_string,
                            "title": "Tidak"
                        }
                    }
                ]
            }
        }
    }
    
    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        logger.info(f"WhatsApp feedback quick replies -> {r.status_code} {r.text}")
        return {"sent": r.ok, "status_code": r.status_code, "response": r.text}
    except Exception as e:
        logger.exception(f"WhatsApp send feedback quick replies failed: {e}")
        return {"sent": False, "error": str(e)}