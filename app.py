from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timezone  # 1. Import timezone
import logging
import asyncio
from contextlib import asynccontextmanager

from routers import webhooks, messaging
from adapters.email import imap_listener_loop

from config import (
    CHATBOT_URL,
    INSTAGRAM_PAGE_ACCESS_TOKEN,
    WHATSAPP_ACCESS_TOKEN,
    EMAIL_PROVIDER,
    AZURE_OAUTH2_ENABLED,
    EMAIL_USER,
    AZURE_EMAIL_USER
)

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("multikarnal")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the email listener in a background thread
    logger.info("Starting background tasks...")
    loop = asyncio.get_event_loop()
    task = loop.create_task(asyncio.to_thread(imap_listener_loop))
    yield
    # Clean up the task on shutdown
    logger.info("Stopping background tasks...")
    task.cancel()


app = FastAPI(title="Multikarnal Orchestrator", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the routers
app.include_router(webhooks.router)
app.include_router(messaging.router)


@app.get("/health")
def health():
    # 2. Use datetime.now(timezone.utc)
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/health/detailed")
def detailed_health():
    """Comprehensive health check."""
    from routers.webhooks import processed_whatsapp_ids, processed_instagram_ids
    from adapters.email import thread_conversations, processed_message_ids
    from adapters.instagram import _typing_stop_events as ig_typing
    from adapters.whatsapp import _typing_stop_events as wa_typing

    return {
        "status": "ok",
        # 3. Use datetime.now(timezone.utc)
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "integrations": {
            "chatbot": {"url": CHATBOT_URL, "configured": bool(CHATBOT_URL)},
            "instagram": {"configured": bool(INSTAGRAM_PAGE_ACCESS_TOKEN)},
            "whatsapp": {"configured": bool(WHATSAPP_ACCESS_TOKEN)},
            "email": {
                "provider": EMAIL_PROVIDER,
                "oauth2": AZURE_OAUTH2_ENABLED,
                "user": EMAIL_USER or AZURE_EMAIL_USER,
            },
        },
        "memory": {
            "instagram_processed": len(processed_instagram_ids),
            "whatsapp_processed": len(processed_whatsapp_ids),
            "email_processed": len(processed_message_ids),
            "email_threads": len(thread_conversations),
            "active_typing_instagram": len(ig_typing),
            "active_typing_whatsapp": len(wa_typing),
        },
    }