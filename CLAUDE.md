# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a multi-channel chatbot orchestrator (Multikarnal Orchestrator) that integrates WhatsApp, Instagram, and Email platforms. It acts as a middleware layer that:
- Receives messages from multiple platforms via webhooks (WhatsApp, Instagram) and IMAP polling (Email)
- Forwards all messages to a centralized chatbot API backend
- Routes responses back to the originating platform

The architecture separates platform-specific message handling from the core chatbot logic, enabling a single AI backend to serve multiple communication channels.

## Development Commands

### Running the Application

**Development mode (with auto-reload):**
```bash
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

**Production mode:**
```bash
python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

**Docker:**
```bash
docker build -t multikarnal-orchestrator .
docker run -p 8000:8000 --env-file .env multikarnal-orchestrator
```

### Environment Setup

Create a virtual environment and install dependencies:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Architecture

### Core Components

**app.py** - FastAPI application entry point
- Initializes FastAPI with lifespan context manager
- Starts background email IMAP listener on startup using `asyncio.to_thread()`
- Registers webhook and messaging routers
- Exposes `/health` endpoint

**config.py** - Configuration management
- Loads all settings from `.env` file using python-dotenv
- Contains credentials for WhatsApp, Instagram, Email (IMAP/SMTP), and the chatbot backend API
- Key settings: `AUTO_REPLY_TO_PLATFORM`, `EMAIL_POLL_INTERVAL_SECONDS`, `MAX_INPUT_CHARS`

**models.py** - Pydantic models
- `IncomingMessage`: Standardized message format from all platforms
- `ChatbotResponse`: Response structure from the chatbot API
- `OutgoingMessage`: Message to be sent to platforms

**chatbot.py** - Chatbot API client
- `call_chatbot_api()`: Makes HTTP POST to `CHATBOT_URL` with standardized payload
- Handles authentication via `X-API-Key` header if `CHATBOT_API_KEY` is set
- Returns `ChatbotResponse` with success status, answer text, and conversation_id

### Routers

**routers/webhooks.py** - Meta platform webhooks
- Implements GET endpoints for webhook verification (WhatsApp and Instagram)
- Implements POST endpoints to receive incoming messages
- Parses platform-specific payload formats and converts to `IncomingMessage`
- Uses fire-and-forget async processing (`asyncio.create_task`) to return 200 OK immediately, preventing Meta webhook timeouts
- Maintains in-memory `processed_message_ids` set for deduplication across webhook retries
- Starts background typing indicator loops during message processing to keep sessions alive
- Calls `accept_message()` from messaging router to process messages

**routers/messaging.py** - Message processing and manual send endpoints
- `accept_message()`: Central message handler that processes all incoming messages
  - Normalizes payload to `IncomingMessage`
  - Calls `call_chatbot_api()` with message details
  - If `AUTO_REPLY_TO_PLATFORM=true`, automatically sends response back to sender
  - Manages conversation threading for email (stores thread_key → conversation_id mappings)
- `/api/send/{platform}`: Manual send endpoints for WhatsApp, Instagram, Email

### Platform Adapters

**adapters/whatsapp.py**
- `send_reply()`: Posts to WhatsApp Business API (graph.facebook.com)
- Automatically splits messages >4096 chars into chunks at newline/space boundaries
- `start_typing_loop()`: Background thread that periodically marks messages as read to keep session alive
- `mark_as_read()`: Sends read receipt for messages
- Requires `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID`

**adapters/instagram.py**
- `send_reply()`: Posts to Instagram Graph API
- Automatically splits messages >1000 chars into chunks at newline/space boundaries
- `start_typing_loop()`: Background thread that sends typing indicators every 15s (max 10 min)
- `send_typing_indicator()`: Sends "typing_on" sender action to show '...' animation
- Requires `INSTAGRAM_PAGE_ACCESS_TOKEN` and `INSTAGRAM_CHATBOT_ID`

**adapters/email.py**
- `send_reply()`: Sends email via SMTP with proper threading headers (In-Reply-To, References)
- `handle_new_emails()`: Fetches UNSEEN emails via IMAP, parses body (strips HTML/quoted text), creates `IncomingMessage`
- `imap_listener_loop()`: Background thread that polls IMAP every `EMAIL_POLL_INTERVAL_SECONDS`
- Maintains in-memory state:
  - `thread_conversations`: Maps email thread_key to chatbot conversation_id for continuity
  - `processed_message_ids`: Prevents duplicate processing

### Message Flow

1. **Incoming message** arrives via webhook (WhatsApp/Instagram) or IMAP poll (Email)
2. **Platform adapter** parses platform-specific format into `IncomingMessage`
3. **accept_message()** in messaging router:
   - Extracts conversation_id (if exists) to maintain context
   - Calls `call_chatbot_api()` with standardized payload
   - For email: looks up conversation_id from `thread_conversations` using thread_key
4. **Chatbot API** returns response with answer and conversation_id
5. **Auto-reply** (if enabled):
   - Routes to appropriate adapter based on platform
   - For email: generates proper threading headers and updates conversation mapping
6. **Response** sent back to user on original platform

### Email Threading Implementation

Email threading ensures multi-turn conversations maintain context:
- **Thread identification**: Uses References header, falls back to In-Reply-To, then Message-ID
- **Conversation mapping**: `thread_conversations[thread_key] = conversation_id`
- **Outgoing emails**: Include In-Reply-To and References headers for proper threading
- **Incoming emails**: Extract thread_key and look up existing conversation_id before calling chatbot

## Configuration Notes

### Required Environment Variables

All platforms require chatbot API settings:
```
CHATBOT_URL - Backend chatbot API endpoint
CHATBOT_API_KEY - API key for authentication (optional)
CHATBOT_TIMEOUT_SECONDS - Request timeout
```

Enable only the platforms you need by providing their credentials in `.env`.

### WhatsApp Setup
- Requires Facebook Business account and WhatsApp Business API access
- `WHATSAPP_VERIFY_TOKEN` must match the token configured in Meta webhook settings
- `WHATSAPP_PHONE_NUMBER_ID` is the WhatsApp Business phone number ID

### Instagram Setup
- Requires Facebook Page with Instagram Business account linked
- `INSTAGRAM_VERIFY_TOKEN` must match Meta webhook settings
- `INSTAGRAM_CHATBOT_ID` is the Facebook App ID

### Email Setup
- Use app passwords (not account passwords) for Gmail/provider security
- IMAP for receiving, SMTP for sending (can be different hosts)
- `EMAIL_POLL_INTERVAL_SECONDS` controls polling frequency (default 30s)

## Code Patterns

### Adding a New Platform

1. Create adapter in `adapters/{platform}.py` with `send_reply()` function
2. Add webhook endpoints in `routers/webhooks.py` (if webhook-based)
3. Add manual send endpoint in `routers/messaging.py`
4. Update `accept_message()` to handle platform-specific routing
5. Add configuration variables to `config.py`

### Conversation State Management

For platforms with threading/conversation context:
- Store mapping of platform thread ID → chatbot conversation_id
- Pass conversation_id to chatbot API for context continuity
- Update mapping when new conversation_id is returned

### Error Handling

All platform adapters return a dict with `sent` boolean and optional `error`/`reason` fields. The messaging router logs failures but does not raise exceptions, allowing partial delivery across platforms.

### Webhook Timeout Prevention

Meta webhooks require a 200 OK response within seconds. The system handles this by:
1. **Immediate response**: Webhooks return 200 OK immediately after parsing and deduplication
2. **Async processing**: Message processing runs in fire-and-forget background tasks via `asyncio.create_task()`
3. **Typing indicators**: Background threads send typing signals to keep user sessions alive during long chatbot API calls
4. **Deduplication**: Message IDs are tracked in `processed_message_ids` to prevent duplicate processing on retries

### Message Chunking

Long messages are automatically split to comply with platform limits:
- **WhatsApp**: 4096 character limit - splits at newlines (preferred) or spaces
- **Instagram**: 1000 character limit - splits at newlines (preferred) or spaces
- **Email**: No chunking, but truncates input at `MAX_INPUT_CHARS` (6000) before sending to chatbot
- Chunking algorithm tries to split at 70%+ of max length to preserve readability