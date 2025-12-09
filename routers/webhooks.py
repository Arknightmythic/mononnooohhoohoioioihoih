import logging
import asyncio
import json
from typing import Set, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request, Response, Query
from fastapi.responses import JSONResponse

from models import IncomingMessage
from config import WHATSAPP_VERIFY_TOKEN, INSTAGRAM_VERIFY_TOKEN, INSTAGRAM_CHATBOT_ID, WHATSAPP_PHONE_NUMBER_ID
from .messaging import accept_message
from adapters import instagram, whatsapp
from database import (
    get_active_instagram_conversation_id, 
    get_active_whatsapp_conversation_id, 
    get_latest_answer_id_from_db,
    get_latest_instagram_conversation_id,
    get_latest_whatsapp_conversation_id
)
from adapters.feedback import send_feedback

logger = logging.getLogger("multikarnal.webhooks")
router = APIRouter()

processed_whatsapp_ids: Set[str] = set()
processed_instagram_ids: Set[str] = set()


async def process_message_async(msg: IncomingMessage):
    try:
        await asyncio.to_thread(accept_message, msg)
    except Exception:
        pass


@router.get("/whatsapp/webhook")
def whatsapp_webhook_verification(
    mode: str = Query(..., alias="hub.mode"),
    token: str = Query(..., alias="hub.verify_token"),
    challenge: str = Query(..., alias="hub.challenge"),
):
    if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")
    else:
        raise HTTPException(status_code=403, detail="Verification token mismatch")


# --- WhatsApp Helper Functions ---

def _get_whatsapp_message_data(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Safe navigation to extract the message object from WhatsApp JSON."""
    if data.get("object") != "whatsapp_business_account":
        return None
    
    entry = data.get("entry", [])
    if not entry or "changes" not in entry[0]:
        return None
        
    changes = entry[0]["changes"][0]
    if changes.get("field") != "messages":
        return None
        
    value = changes.get("value", {})
    if "messages" not in value or not value.get("messages"):
        return None
        
    return value["messages"][0]


def _handle_whatsapp_feedback(message_data: Dict[str, Any]):
    """Processes interactive button replies (feedback) with DEBUG logs."""
    logger.info(f"DEBUG WA: Menerima event feedback: {json.dumps(message_data)}")

    try:
        interactive = message_data.get("interactive", {})
        button_reply = interactive.get("button_reply", {})
        button_id = button_reply.get("id")
        
        logger.info(f"DEBUG WA: Button ID diterima: {button_id}")

        if not button_id or not button_id.startswith(("feedback_good", "feedback_bad")):
            logger.warning(f"DEBUG WA: Button ID tidak valid: {button_id}")
            return

        feedback_mapping = {"feedback_good": "good", "feedback_bad": "bad"}
        split_button_id = button_id.split("-")
        feedback_type = feedback_mapping.get(split_button_id[0])

        if not feedback_type or len(split_button_id) <= 1:
            logger.warning(f"DEBUG WA: Gagal parsing tipe/ID dari: {button_id}")
            return

        phone = message_data.get("from")
        answer_id = int(split_button_id[1])

        # [PERUBAHAN UTAMA] Menggunakan get_latest... untuk WhatsApp
        conversation_id = get_latest_whatsapp_conversation_id(phone)

        logger.info(f"DEBUG WA: Phone: {phone}, Conv ID (Latest): {conversation_id}, Answer ID: {answer_id}")

        if conversation_id:
            success = send_feedback(conversation_id, feedback_type, answer_id)
            if success:
                logger.info(f"DEBUG WA: Feedback BERHASIL dikirim. conv_id={conversation_id}")
            else:
                logger.error("DEBUG WA: Feedback GAGAL dikirim (API Error).")
        else:
            logger.warning("DEBUG WA: Feedback GAGAL. Conversation ID tidak ditemukan.")

        message_id = message_data.get("id")
        if message_id:
            whatsapp.mark_as_read(message_id)
            
    except Exception as e:
        logger.exception(f"DEBUG WA: Error di _handle_whatsapp_feedback: {e}")


def _handle_whatsapp_text(message_data: Dict[str, Any]):
    """Processes standard text messages."""
    message_id = message_data.get("id")
    
    # Deduplication
    if message_id and message_id in processed_whatsapp_ids:
        return

    if message_id:
        processed_whatsapp_ids.add(message_id)
        whatsapp.mark_as_read(message_id)

    phone = message_data["from"]
    query = message_data["text"]["body"]
    
    conversation_id = get_active_whatsapp_conversation_id(phone) or ""

    msg = IncomingMessage(
        platform_unique_id=phone,
        query=query,
        conversation_id=conversation_id,
        platform="whatsapp",
        metadata=None
    )

    _ = asyncio.create_task(process_message_async(msg))


@router.post("/whatsapp/webhook")
async def whatsapp_webhook_handler(request: Request):
    data = await request.json()

    try:
        message_data = _get_whatsapp_message_data(data)
        if not message_data:
            return JSONResponse(content={"status": "ok"})

        sender_id = message_data.get("from")
        if str(sender_id) == str(WHATSAPP_PHONE_NUMBER_ID):
            return JSONResponse(content={"status": "ok"})

        msg_type = message_data.get("type")

        if msg_type == "interactive":
            _handle_whatsapp_feedback(message_data)
        elif msg_type == "text":
            _handle_whatsapp_text(message_data)

    except (KeyError, IndexError) as e:
        logger.error(f"DEBUG WA: Struktur JSON tidak sesuai: {e}")
        pass
    except Exception as e:
        logger.exception(f"DEBUG WA: Critical Error: {e}")
        pass

    return JSONResponse(content={"status": "ok"})


@router.get("/instagram/webhook")
def instagram_webhook_verification(
    mode: str = Query(..., alias="hub.mode"),
    token: str = Query(..., alias="hub.verify_token"),
    challenge: str = Query(..., alias="hub.challenge"),
):
    if mode == "subscribe" and token == INSTAGRAM_VERIFY_TOKEN:
        return Response(content=challenge, media_type="text/plain")
    else:
        raise HTTPException(status_code=403, detail="Verification token mismatch")


# --- Instagram Helper Functions ---

def _get_instagram_messaging_event(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Safe navigation to extract the messaging event from Instagram JSON."""
    if data.get("object") != "instagram":
        return None
    try:
        return data["entry"][0]["messaging"][0]
    except (KeyError, IndexError):
        return None


def _handle_instagram_feedback(messaging_event: Dict[str, Any]):
    """Processes quick replies (feedback) with DEBUG logs."""
    logger.info(f"DEBUG IG: Menerima event feedback: {json.dumps(messaging_event)}")

    try:
        quick_reply = messaging_event["message"]["quick_reply"]
        payload = quick_reply.get("payload")
        
        logger.info(f"DEBUG IG: Payload diterima: {payload}")
        
        if not payload or not (payload.startswith("good") or payload.startswith("bad")):
            logger.warning(f"DEBUG IG: Payload tidak valid atau format salah: {payload}")
            return

        user_id = messaging_event["sender"]["id"]
        
        conversation_id = get_latest_instagram_conversation_id(user_id)
        
        logger.info(f"DEBUG IG: User ID: {user_id}, Conversation ID (Latest) dari DB: {conversation_id}")
        
        if "-" in payload:
            split_payload = payload.split("-")
            feedback_type = split_payload[0]
            answer_id = int(split_payload[1]) if len(split_payload) > 1 else None
        else:
            feedback_type = payload
            logger.info("DEBUG IG: Payload tipe lama, mencari answer_id terakhir dari DB...")
            answer_id = get_latest_answer_id_from_db(conversation_id) if conversation_id else None

        logger.info(f"DEBUG IG: Hasil Parse -> Type: {feedback_type}, Answer ID: {answer_id}")

        if conversation_id and answer_id:
            success = send_feedback(conversation_id, feedback_type, answer_id=answer_id)
            if success:
                logger.info(f"DEBUG IG: Feedback BERHASIL dikirim ke Backend. conv_id={conversation_id}")
            else:
                logger.error(f"DEBUG IG: Feedback GAGAL dikirim ke Backend (API Error).")
        else:
            logger.warning(f"DEBUG IG: Gagal kirim feedback. Syarat tidak penuhi. Conversation ID: {conversation_id}, Answer ID: {answer_id}")

    except Exception as e:
        logger.exception(f"DEBUG IG: Error tidak terduga di _handle_instagram_feedback: {e}")


def _handle_instagram_text(messaging_event: Dict[str, Any]):
    """Processes standard text messages and manages typing indicators."""
    message_id = messaging_event.get("message", {}).get("mid")
    user_id = messaging_event["sender"]["id"]

    if str(user_id) == str(INSTAGRAM_CHATBOT_ID):
        return

    # Deduplication
    if message_id and message_id in processed_instagram_ids:
        return

    if message_id:
        processed_instagram_ids.add(message_id)

    query = messaging_event["message"]["text"]
    conversation_id = get_active_instagram_conversation_id(user_id) or ""

    msg = IncomingMessage(
        platform_unique_id=user_id,
        query=query,
        conversation_id=conversation_id,
        platform="instagram",
        metadata=None
    )

    instagram.start_typing_loop(user_id)
    _ = asyncio.create_task(process_message_async(msg))


@router.post("/instagram/webhook")
async def instagram_webhook_handler(request: Request):
    data = await request.json()

    try:
        messaging_event = _get_instagram_messaging_event(data)
        if not messaging_event:
            return JSONResponse(content={"status": "ok"})

        message_obj = messaging_event.get("message", {})

        if "quick_reply" in message_obj:
            _handle_instagram_feedback(messaging_event)
        elif "text" in message_obj:
            _handle_instagram_text(messaging_event)

    except (KeyError, IndexError) as e:
        logger.error(f"DEBUG IG: Struktur JSON Webhook tidak sesuai harapan: {e}")
        pass
    except Exception as e:
        logger.exception(f"DEBUG IG: Critical Error di webhook handler: {e}")
        pass

    return JSONResponse(content={"status": "ok"})