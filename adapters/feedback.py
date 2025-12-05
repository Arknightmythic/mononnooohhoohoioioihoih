import requests
import logging
from config import FEEDBACK_API_URL, FEEDBACK_API_KEY

logger = logging.getLogger("feedback")

def send_feedback(conversation_id: str, feedback: str, answer_id: int = None):
    payload = {
        "session_id": conversation_id,
        "feedback": feedback == "good"
    }
    
    if answer_id is not None:
        payload["answer_id"] = answer_id
    
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": FEEDBACK_API_KEY
    }
    
    try:
        resp = requests.post(FEEDBACK_API_URL, json=payload, headers=headers, timeout=10)
        logger.info(f"Feedback sent: {resp.status_code} {resp.text}")
        return resp.ok
    except Exception as e:
        logger.error(f"Failed to send feedback: {e}")
        return False