import logging
import asyncio
import json
from typing import Set
from fastapi import APIRouter, HTTPException, Request, Response, Query
from fastapi.responses import JSONResponse

from models import IncomingMessage
from config import WHATSAPP_VERIFY_TOKEN, INSTAGRAM_VERIFY_TOKEN, INSTAGRAM_CHATBOT_ID, WHATSAPP_PHONE_NUMBER_ID
from .messaging import accept_message
from adapters import instagram, whatsapp
from database import get_active_instagram_conversation_id, get_active_whatsapp_conversation_id, get_latest_answer_id_from_db
from adapters.feedback import send_feedback

logger = logging.getLogger("multikarnal.webhooks")
router = APIRouter()

# Platform-specific deduplication
processed_whatsapp_ids: Set[str] = set()
processed_instagram_ids: Set[str] = set()


async def process_message_async(msg: IncomingMessage):
    """Process message asynchronously without blocking webhook response"""
    try:
        await asyncio.to_thread(accept_message, msg)
    except Exception as e:
        logger.exception(f"Error processing {msg.platform} message: {e}")


@router.get("/whatsapp/webhook")
def whatsapp_webhook_verification(
    mode: str = Query(..., alias="hub.mode"),
    token: str = Query(..., alias="hub.verify_token"),
    challenge: str = Query(..., alias="hub.challenge"),
):
    """WhatsApp webhook verification"""
    if mode == "subscribe" and token == WHATSAPP_VERIFY_TOKEN:
        logger.info("WhatsApp webhook verified")
        return Response(content=challenge, media_type="text/plain")
    else:
        logger.warning("WhatsApp webhook verification failed")
        raise HTTPException(status_code=403, detail="Verification token mismatch")


@router.post("/whatsapp/webhook")
async def whatsapp_webhook_handler(request: Request):
    """WhatsApp webhook handler"""
    data = await request.json()

    try:
        if data.get("object") == "whatsapp_business_account":
            entry = data.get("entry", [])
            if not entry or "changes" not in entry[0]:
                logger.info("WhatsApp webhook: No changes in payload")
                return JSONResponse(content={"status": "ok", "note": "no changes in payload"})
            changes = entry[0]["changes"][0]
            if changes.get("field") == "messages":
                value = changes.get("value", {})
                if "messages" not in value or not value.get("messages"):
                    logger.info("WhatsApp webhook: No messages in payload (likely a status update)")
                    return JSONResponse(content={"status": "ok", "note": "no messages in payload"})
                message_data = value["messages"][0]
                message_id = message_data.get("id")

                # Ignore messages sent by the bot itself
                sender_id = message_data.get("from")
                if str(sender_id) == str(WHATSAPP_PHONE_NUMBER_ID):
                    logger.info(f"Ignored message from self (bot): {sender_id}")
                    return JSONResponse(content={"status": "ok", "note": "ignored self-message"})

                # --- FEEDBACK BUTTON HANDLING ---
                if message_data.get("type") == "interactive":
                    interactive = message_data.get("interactive", {})
                    button_reply = interactive.get("button_reply", {})
                    button_id = button_reply.get("id")
                    
                    if button_id:
                        feedback_mapping = {
                            "feedback_good": "good",
                            "feedback_bad": "bad"
                        }

                        split_button_id = button_id.split("-")
                        print("SPLIT BUTTON ID:", split_button_id[1])
                        feedback_type = feedback_mapping.get(split_button_id[0])
                        
                        if feedback_type:
                            phone = message_data.get("from")
                            conversation_id = get_active_whatsapp_conversation_id(phone)
                            
                            logger.info(f"Received WhatsApp feedback: {feedback_type}, conversation_id: {conversation_id}, answer_id: {split_button_id[1]}")
                            print(type(split_button_id[1]))
                            
                            if conversation_id and feedback_type:
                                send_feedback(conversation_id, feedback_type, "whatsapp", int(split_button_id[1]))
                            
                            # Mark feedback message as read
                            if message_id:
                                whatsapp.mark_as_read(message_id)
                        
                        return JSONResponse(content={"status": "ok", "note": "feedback received"})

                # Handle regular text messages
                if message_data.get("type") == "text":
                    # Use WhatsApp-specific set
                    if message_id and message_id in processed_whatsapp_ids:
                        return JSONResponse(content={"status": "ok", "note": "duplicate"})

                    if message_id:
                        processed_whatsapp_ids.add(message_id)

                    phone = message_data["from"]
                    query = message_data["text"]["body"]

                    # Mark message as read immediately
                    if message_id:
                        whatsapp.mark_as_read(message_id)

                    # --- NEW LOGIC: Check DB for active conversation ---
                    conversation_id = get_active_whatsapp_conversation_id(phone)
                    if not conversation_id:
                        conversation_id = ""  # Start new conversation

                    # Do NOT send WhatsApp metadata to chatbot/backend
                    msg = IncomingMessage(
                        platform_unique_id=phone,
                        query=query,
                        conversation_id=conversation_id,
                        platform="whatsapp",
                        metadata=None  # No metadata
                    )

                    asyncio.create_task(process_message_async(msg))

    except (KeyError, IndexError) as e:
        logger.error(f"Failed to parse WhatsApp webhook: {e}")
        pass

    return JSONResponse(content={"status": "ok"})


@router.get("/instagram/webhook")
def instagram_webhook_verification(
    mode: str = Query(..., alias="hub.mode"),
    token: str = Query(..., alias="hub.verify_token"),
    challenge: str = Query(..., alias="hub.challenge"),
):
    """Instagram webhook verification"""
    if mode == "subscribe" and token == INSTAGRAM_VERIFY_TOKEN:
        logger.info("Instagram webhook verified")
        return Response(content=challenge, media_type="text/plain")
    else:
        logger.warning("Instagram webhook verification failed")
        raise HTTPException(status_code=403, detail="Verification token mismatch")


@router.post("/instagram/webhook")
async def instagram_webhook_handler(request: Request):
    """Instagram webhook handler"""
    data = await request.json()

    try:
        if data.get("object") == "instagram":
            messaging_event = data["entry"][0]["messaging"][0]
            # --- FEEDBACK BUTTON HANDLING ---
            if "message" in messaging_event and "quick_reply" in messaging_event["message"]:
                quick_reply = messaging_event["message"]["quick_reply"]
                payload = quick_reply.get("payload")
                if payload:
                    try:
                        try:
                            feedback_data = json.loads(payload)
                            feedback_type = feedback_data.get("feedback")
                        except Exception:
                            feedback_type = payload
                        
                        user_id = messaging_event["sender"]["id"]
                        conversation_id = get_active_instagram_conversation_id(user_id)
                        
                        # Get answer_id from DB instead of cache
                        answer_id = get_latest_answer_id_from_db(conversation_id) if conversation_id else None
                        
                        logger.info(f"Received Instagram feedback: {feedback_type}, conversation_id: {conversation_id}, answer_id: {answer_id}")
                        
                        if conversation_id and feedback_type:
                            send_feedback(conversation_id, feedback_type, answer_id=answer_id)
                    except Exception as e:
                        logger.error(f"Failed to parse feedback payload: {e}")
                
                return JSONResponse(content={"status": "ok", "note": "feedback received"})

            if "message" in messaging_event and "text" in messaging_event["message"]:
                message_id = messaging_event.get("message", {}).get("mid")

                # Ignore messages sent by the bot itself
                user_id = messaging_event["sender"]["id"]
                if str(user_id) == str(INSTAGRAM_CHATBOT_ID):
                    logger.info(f"Ignored message from self (bot): {user_id}")
                    return JSONResponse(content={"status": "ok", "note": "ignored self-message"})

                # Use Instagram-specific set
                if message_id and message_id in processed_instagram_ids:
                    return JSONResponse(content={"status": "ok", "note": "duplicate"})

                if message_id:
                    processed_instagram_ids.add(message_id)

                query = messaging_event["message"]["text"]

                # --- NEW LOGIC: Check DB for active conversation ---
                conversation_id = get_active_instagram_conversation_id(user_id)
                if not conversation_id:
                    conversation_id = ""  # Start new conversation

                # Do NOT send Instagram metadata to chatbot/backend
                msg = IncomingMessage(
                    platform_unique_id=user_id,
                    query=query,
                    conversation_id=conversation_id,
                    platform="instagram",
                    metadata=None  # No metadata
                )

                instagram.start_typing_loop(user_id)
                asyncio.create_task(process_message_async(msg))

    except (KeyError, IndexError) as e:
        logger.error(f"Failed to parse Instagram webhook: {e}")
        pass

    return JSONResponse(content={"status": "ok"})