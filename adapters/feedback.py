import requests
import logging
from config import FEEDBACK_API_URL, FEEDBACK_API_KEY

logger = logging.getLogger("feedback")

def send_feedback(conversation_id: str, feedback: str, answer_id: int = None):
    # 1. Cek apakah URL sudah diset
    if not FEEDBACK_API_URL:
        logger.error("❌ GAGAL: FEEDBACK_API_URL belum diset di environment variables (.env).")
        return False

    payload = {
        "session_id": conversation_id,
        "feedback": feedback == "good"
    }
    
    if answer_id is not None:
        payload["answer_id"] = answer_id
    
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": FEEDBACK_API_KEY if FEEDBACK_API_KEY else ""
    }
    
    try:
        # 2. Log percobaan pengiriman dengan debug info yang jelas
        logger.info(f"Mengirim feedback ke {FEEDBACK_API_URL}. Payload: {payload}")
        
        # FIXED: Menggunakan f-string agar nilai tercetak dengan benar di log
        logger.info(f"DEBUG CREDENTIALS: URL={FEEDBACK_API_URL} | KEY={FEEDBACK_API_KEY}")
        
        resp = requests.post(FEEDBACK_API_URL, json=payload, headers=headers, timeout=10)
        
        # 3. Cek status code
        if not resp.ok:
            logger.error(f"❌ API Feedback Error: Status {resp.status_code} | Response: {resp.text}")
            return False
            
        logger.info("✅ Feedback berhasil dikirim.")
        return True
        
    except Exception as e:
        # 4. Log exception lengkap jika terjadi error koneksi/python
        logger.exception(f"❌ Exception saat mengirim feedback: {e}")
        return False