import uuid
# import hashlib
# from datetime import datetime

# def generate_conversation_id_whatsapp(phone: str) -> str:
#     """
#     Generate a stable conversation_id for WhatsApp based on phone + today's date.
#     This ensures all messages from the same phone number on the same day
#     share the same conversation in the chatbot.
#     """
#     date_str = datetime.now().strftime("%Y-%m-%d")
#     seed = f"whatsapp:{phone}:{date_str}"
#     return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))

# def generate_conversation_id_instagram(user_id: str) -> str:
#     """
#     Generate a stable conversation_id for Instagram based on user_id + today's date.
#     """
#     date_str = datetime.now().strftime("%Y-%m-%d")
#     seed = f"instagram:{user_id}:{date_str}"
#     return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))

def generate_conversation_id_email(sender_email: str, thread_key: str) -> str:
    """
    Generate a stable UUID conversation_id for Email based on username + full thread_key.
    Uses email username + full thread_key as seed for deterministic UUID generation.
    """
    # Extract username (part before @)
    email_lower = sender_email.lower().strip()
    username = email_lower.split('@')[0] if '@' in email_lower else email_lower

    # Use the full thread_key (not a hash)
    thread_clean = thread_key.strip() if thread_key else ""
    seed = f"email:{username}:{thread_clean}"

    # Same seed always produces same UUID
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))