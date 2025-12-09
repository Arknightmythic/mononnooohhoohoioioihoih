# Multikarnal Orchestrator

A multi-channel orchestrator that connects WhatsApp, Instagram, and Email to a central chatbot API. It receives messages from users, forwards them to the chatbot, and sends the chatbot's replies back to the original platform.

## How It Works

- **Receives messages** from WhatsApp, Instagram, or Email via webhooks or polling.
- **Checks for an active conversation** in the database for WhatsApp and Instagram (by user/phone and platform). If none, starts a new conversation.
- **Forwards the message** to the chatbot API with the correct conversation context.
- **Sends the chatbot's reply** back to the user on the original platform.
- **Ignores messages sent by the bot itself** to prevent reply loops.
- **Email**: Uses IMAP polling or Microsoft Graph API to receive emails and SMTP or Graph API to send replies.

## Environment Variables (`.env`)

Configure your `.env` file with these keys:

```env
# Chatbot Config
CHATBOT_URL="http://your-chatbot-api"
CHATBOT_API_KEY="your_chatbot_api_key"
CHATBOT_TIMEOUT_SECONDS=30
CHATBOT_MAX_RETRIES=5
CHATBOT_RETRY_DELAY=5

# Backend Config
BACKEND_API_URL="https://your-backend-api"
BACKEND_API_KEY="your_backend_api_key"

# General
AUTO_REPLY_TO_PLATFORM=false
EMAIL_POLL_INTERVAL_SECONDS=5
MAX_INPUT_CHARS=6000

# Database
DB_HOST=your_db_host
DB_PORT=your_db_port
DB_NAME="your_db_name"
DB_USER="your_db_user"
DB_PASS="your_db_password"

# Instagram
INSTAGRAM_PAGE_ACCESS_TOKEN="your_instagram_page_access_token"
INSTAGRAM_CHATBOT_ID="your_instagram_app_id"
INSTAGRAM_VERIFY_TOKEN="your_instagram_verify_token"

# WhatsApp
WHATSAPP_ACCESS_TOKEN="your_whatsapp_access_token"
WHATSAPP_PHONE_NUMBER_ID="your_whatsapp_phone_number_id"
WHATSAPP_VERIFY_TOKEN="your_whatsapp_verify_token"

# Email 
EMAIL_HOST="imap.gmail.com"
EMAIL_PORT=993
EMAIL_USER="your_email@gmail.com"
EMAIL_PASS="your_email_password"
SMTP_HOST="smtp.gmail.com"
SMTP_PORT=465
```

## Running the Application

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Start the server:**
   ```bash
   uvicorn app:app --host 0.0.0.0 --port 9798 --reload
   ```

## API Endpoints

- `GET /health` — Health check
- `POST /whatsapp/webhook` — Receives WhatsApp messages
- `POST /instagram/webhook` — Receives Instagram messages
- `POST /api/send/reply` — Send a reply to a user on any platform

---

**Summary:**  
Multikarnal orchestrates chat between users and a chatbot across WhatsApp, Instagram, and Email, maintaining conversation context and preventing reply loops.