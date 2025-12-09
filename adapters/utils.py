import requests
import logging

logger = logging.getLogger("meta_api")

# Shared Constants
JSON_CONTENT_TYPE = "application/json"
DEFAULT_TIMEOUT = 10
API_VERSION = "v24.0"

def split_text_smartly(text: str, max_length: int) -> list[str]:
    """
    Splits text into chunks, respecting word boundaries and newlines.
    """
    if len(text) <= max_length:
        return [text]

    chunks = []
    while text:
        if len(text) <= max_length:
            chunks.append(text)
            break

        split_at = max_length
        # Try to split at the last newline within the limit
        last_newline = text[:max_length].rfind('\n')
        
        if last_newline > max_length * 0.7:
            split_at = last_newline + 1
        else:
            # Fallback to the last space
            last_space = text[:max_length].rfind(' ')
            if last_space > max_length * 0.7:
                split_at = last_space + 1

        chunks.append(text[:split_at].strip())
        text = text[split_at:].strip()
    
    return chunks

def make_meta_request(method: str, url: str, token: str, payload: dict = None) -> dict:
    """
    Generic wrapper for Meta Graph API requests to handle headers and error catching.
    """
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": JSON_CONTENT_TYPE
    }

    try:
        if method.upper() == "POST":
            response = requests.post(url, json=payload, headers=headers, timeout=DEFAULT_TIMEOUT)
        else:
            response = requests.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
            
        # Optional: raise for status if you want to catch HTTP errors as exceptions
        # response.raise_for_status() 
        
        return {
            "sent": response.ok, 
            "success": response.ok, # unified key
            "status_code": response.status_code, 
            "response": response.text,
            "data": response.json() if response.ok else None
        }
    except Exception as e:
        logger.error(f"API Request Failed: {str(e)}")
        return {"sent": False, "success": False, "error": str(e)}