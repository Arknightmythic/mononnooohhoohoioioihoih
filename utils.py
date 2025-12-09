import uuid

def generate_conversation_id_email(sender_email: str, thread_key: str) -> str:
    """
    Generate a stable UUID conversation_id for Email based on username + full thread_key.
    Uses email username + full thread_key as seed for deterministic UUID generation.
    """
    email_lower = sender_email.lower().strip()
    username = email_lower.split('@')[0] if '@' in email_lower else email_lower

    thread_clean = thread_key.strip() if thread_key else ""
    seed = f"email:{username}:{thread_clean}"

    return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))