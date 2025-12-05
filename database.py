import os
from dotenv import load_dotenv
from psycopg_pool import ConnectionPool

load_dotenv(override=True)

DB_POOL = ConnectionPool(
    conninfo=(
        f"dbname={os.getenv('DB_NAME')} "
        f"user={os.getenv('DB_USER')} "
        f"password={os.getenv('DB_PASS')} "
        f"host={os.getenv('DB_HOST')} "
        f"port={os.getenv('DB_PORT', '30432')}"
    ),
    min_size=1,
    max_size=5,
    timeout=10
)

def insert_email_metadata(conversation_id: str, subject: str, in_reply_to: str, references: str, thread_key: str):
    in_reply_to_clean = in_reply_to.strip() if in_reply_to else None
    thread_key_clean = thread_key.strip() if thread_key else None

    with DB_POOL.connection() as conn:
        with conn.cursor() as cursor:
            # Check if conversation_id already exists
            cursor.execute(
                "SELECT 1 FROM bkpm.email_metadata WHERE conversation_id = %s LIMIT 1",
                (conversation_id,)
            )
            exists = cursor.fetchone()
            if exists:
                return  

            query = """
                INSERT INTO bkpm.email_metadata (conversation_id, subject, in_reply_to, "references", thread_key)
                VALUES (%s, %s, %s, %s, %s)
            """
            cursor.execute(query, (conversation_id, subject, in_reply_to_clean, references, thread_key_clean))
            conn.commit()

def get_email_metadata(conversation_id: str):
    with DB_POOL.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT subject, in_reply_to, "references", thread_key
                FROM bkpm.email_metadata
                WHERE conversation_id = %s
                LIMIT 1
                """,
                (conversation_id,)
            )
            row = cursor.fetchone()
            if row:
                return {
                    "subject": row[0],
                    "in_reply_to": row[1],
                    "references": row[2],
                    "thread_key": row[3]
                }
    return None

def get_active_instagram_conversation_id(platform_unique_id: str):
    with DB_POOL.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, end_timestamp
                FROM bkpm.conversations
                WHERE platform_unique_id = %s AND platform = 'instagram'
                ORDER BY start_timestamp DESC
                LIMIT 1
                """,
                (platform_unique_id,)
            )
            row = cursor.fetchone()
            if row:
                conversation_id, end_timestamp = row
                if end_timestamp is None:
                    return str(conversation_id) 
    return None

def get_active_whatsapp_conversation_id(platform_unique_id: str):
    with DB_POOL.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, end_timestamp
                FROM bkpm.conversations
                WHERE platform_unique_id = %s AND platform = 'whatsapp'
                ORDER BY start_timestamp DESC
                LIMIT 1
                """,
                (platform_unique_id,)
            )
            row = cursor.fetchone()
            if row:
                conversation_id, end_timestamp = row
                if end_timestamp is None:
                    return str(conversation_id) 
    return None

def get_latest_answer_id_from_db(conversation_id: str) -> int:
    import logging
    logger = logging.getLogger("database")
    
    with DB_POOL.connection() as conn:
        with conn.cursor() as cursor:
            # Get the latest id for this session_id
            cursor.execute(
                """
                SELECT id
                FROM bkpm.chat_history
                WHERE session_id = %s
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (conversation_id,)
            )
            row = cursor.fetchone()
            if row and row[0]:
                message_id = int(row[0])
                logger.info(f"✅ Found latest chat_history.id: {message_id} for conversation {conversation_id}")
                return message_id
            else:
                logger.warning(f"❌ No chat_history found for conversation {conversation_id}")
    return None