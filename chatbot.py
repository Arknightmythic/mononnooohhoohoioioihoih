import requests
import logging
import time
import json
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


def call_chatbot_api(payload: dict, max_retries: int = 5, retry_delay: int = 5) -> ChatbotResponse:
    """
    Call backend API or chatbot API with retry logic, depending on AUTO_REPLY_TO_PLATFORM.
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

    # Log the full payload sent to backend, beautified as JSON
    logger.info("Payload sent to backend:\n%s", json.dumps(payload, indent=2, ensure_ascii=False))

    last_error = None
    current_delay = retry_delay

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Calling API (attempt {attempt}/{max_retries}) -> {target_url}")
            
            resp = requests.post(
                target_url, 
                json=payload, 
                headers=headers, 
                timeout=CHATBOT_TIMEOUT_SECONDS
            )
            
            body = resp.json() if resp.ok else {"error": resp.text}

            # Log the backend response body
            logger.info("Backend response:\n%s", json.dumps(body, indent=2, ensure_ascii=False))

            if not resp.ok:
                logger.warning(f"API error {resp.status_code}: {body}")
                last_error = f"HTTP {resp.status_code}: {str(body)}"
                
                if 500 <= resp.status_code < 600:
                    if attempt < max_retries:
                        logger.info(f"Retrying in {current_delay}s...")
                        time.sleep(current_delay)
                        current_delay *= 2
                        continue
                else:
                    return ChatbotResponse(success=False, answer=str(body))
            
            logger.info(f"API response received (attempt {attempt})")

            # --- Updated extraction logic for new payload ---
            data = body.get("data", {})
            answer = data.get("answer", body.get("answer", ""))
            conversation_id = data.get("conversation_id", body.get("conversation_id", ""))

            return ChatbotResponse(
                success=True,
                answer=answer,
                conversation_id=conversation_id,
                raw=body
            )
            
        except requests.exceptions.Timeout as e:
            last_error = f"Timeout after {CHATBOT_TIMEOUT_SECONDS}s"
            logger.warning(f"API timeout (attempt {attempt}/{max_retries})")
            
        except requests.exceptions.ConnectionError as e:
            last_error = f"Connection failed: {str(e)}"
            logger.warning(f"Cannot connect to API (attempt {attempt}/{max_retries})")
            
        except Exception as e:
            last_error = str(e)
            logger.exception(f"API request failed (attempt {attempt}/{max_retries}): {e}")
        
        if attempt < max_retries:
            logger.info(f"Retrying in {current_delay}s... ({max_retries - attempt} attempts left)")
            time.sleep(current_delay)
            current_delay *= 2
    
    logger.error(f"All {max_retries} attempts failed. Last error: {last_error}")
    return ChatbotResponse(
        success=False, 
        answer=f"Service temporarily unavailable. Last error: {last_error}"
    )