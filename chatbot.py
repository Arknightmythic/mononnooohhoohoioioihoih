import requests
import logging
import time
import json
from datetime import datetime
from config import (
    BACKEND_API_URL,
    BACKEND_API_KEY,
    CHATBOT_API_KEY,
    CHATBOT_TIMEOUT_SECONDS,
    CHATBOT_URL,
    AUTO_REPLY_TO_PLATFORM
)
from models import ChatbotResponse

logger = logging.getLogger("chatbot")

# 3. Define a constant for the busy message
ERROR_MESSAGE_BUSY = "Mohon maaf, AI sedang sibuk. Silakan coba lagi nanti."

# 1. & 2. Removed unused parameters 'max_retries' and 'retry_delay'
def call_chatbot_api(payload: dict) -> ChatbotResponse:
    """
    Call backend API or chatbot API with single attempt.
    Returns "AI sedang sibuk" message if request fails or status is not 200.
    """
    headers = {"Content-Type": "application/json"}

    if AUTO_REPLY_TO_PLATFORM:
        target_url = CHATBOT_URL
        api_key = CHATBOT_API_KEY
    else:
        target_url = BACKEND_API_URL
        api_key = BACKEND_API_KEY

    if api_key:
        headers["X-API-Key"] = api_key

    try:
        hit_time = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        logger.info(f"[{hit_time}] 🔵 Calling API -> {target_url}")
        
        start_time = time.time()
        resp = requests.post(
            target_url, 
            json=payload, 
            headers=headers, 
            timeout=CHATBOT_TIMEOUT_SECONDS
        )
        elapsed = time.time() - start_time
        
        response_time = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        
        # If status is NOT 200, return "AI sedang sibuk"
        if resp.status_code != 200:
            logger.warning(f"[{response_time}] ❌ API returned {resp.status_code} (took {elapsed:.2f}s)")
            return ChatbotResponse(
                success=False, 
                answer=ERROR_MESSAGE_BUSY
            )
        
        logger.info(f"[{response_time}] ✅ API responded with 200 OK (took {elapsed:.2f}s)")

        # Extract data from response
        body = resp.json() if resp.ok else {"error": resp.text}
        data = body.get("data", {})
        answer = data.get("answer", body.get("answer", ""))
        conversation_id = data.get("conversation_id", body.get("conversation_id", ""))

        return ChatbotResponse(
            success=True,
            answer=answer,
            conversation_id=conversation_id,
            raw=body
        )
        
    except requests.exceptions.Timeout:
        timeout_time = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        logger.warning(f"[{timeout_time}] ⏱️ API timeout after {CHATBOT_TIMEOUT_SECONDS}s")
        return ChatbotResponse(
            success=False, 
            answer=ERROR_MESSAGE_BUSY
        )
        
    except requests.exceptions.ConnectionError:
        error_time = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        logger.warning(f"[{error_time}] 🔌 Cannot connect to API")
        return ChatbotResponse(
            success=False, 
            answer=ERROR_MESSAGE_BUSY
        )
        
    except Exception as e:
        error_time = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        logger.error(f"[{error_time}] ❌ API request failed: {e}")
        return ChatbotResponse(
            success=False, 
            answer=ERROR_MESSAGE_BUSY
        )