import os
from dotenv import load_dotenv

load_dotenv(override=True)

CHATBOT_URL = os.getenv("CHATBOT_URL")
BACKEND_API_URL = os.getenv("BACKEND_API_URL")
CHATBOT_API_KEY = os.getenv("CHATBOT_API_KEY")
BACKEND_API_KEY = os.getenv("BACKEND_API_KEY")

# Hardcoded Feedback API settings
FEEDBACK_API_URL = "https://dev-bkpm.cloud-ioh.com/api/chat/multichannel/feedback"
FEEDBACK_API_KEY = "BangJumAwesome"

CHATBOT_TIMEOUT_SECONDS = int(os.getenv("CHATBOT_TIMEOUT_SECONDS") or "30")
CHATBOT_MAX_RETRIES = int(os.getenv("CHATBOT_MAX_RETRIES") or "0")  # Changed from 5 to 0
CHATBOT_RETRY_DELAY = int(os.getenv("CHATBOT_RETRY_DELAY") or "5")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

INSTAGRAM_PAGE_ACCESS_TOKEN = os.getenv("INSTAGRAM_PAGE_ACCESS_TOKEN", "")
INSTAGRAM_CHATBOT_ID = os.getenv("INSTAGRAM_CHATBOT_ID", "")
INSTAGRAM_VERIFY_TOKEN = os.getenv("INSTAGRAM_VERIFY_TOKEN", "instagram-secret-token")

WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "whatsapp-secret-token")

# Email settings - Dual mode: Gmail (primary) or Azure (fallback)
# Auto-detect which credentials are configured

# Azure/Office 365 settings (OAuth2)
AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID", "").strip()
AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET", "").strip()
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID", "").strip()
AZURE_EMAIL_USER = os.getenv("AZURE_EMAIL_USER", "").strip()
AZURE_EMAIL_HOST = os.getenv("AZURE_EMAIL_HOST", "").strip()
AZURE_EMAIL_PORT = int(os.getenv("AZURE_EMAIL_PORT") or "993")
AZURE_SMTP_HOST = os.getenv("AZURE_SMTP_HOST", "").strip()
AZURE_SMTP_PORT = int(os.getenv("AZURE_SMTP_PORT") or "587")

# Legacy password-based auth (deprecated)
AZURE_EMAIL_PASS = os.getenv("AZURE_EMAIL_PASS", "").strip()
AZURE_SMTP_USERNAME = os.getenv("AZURE_SMTP_USERNAME", "").strip()
AZURE_SMTP_PASSWORD = os.getenv("AZURE_SMTP_PASSWORD", "").strip()

# Gmail settings (from original .env)
GMAIL_EMAIL_HOST = os.getenv("EMAIL_HOST", "").strip()
GMAIL_EMAIL_PORT = int(os.getenv("EMAIL_PORT") or "993")
GMAIL_EMAIL_USER = os.getenv("EMAIL_USER", "").strip()
GMAIL_EMAIL_PASS = os.getenv("EMAIL_PASS", "").strip()
GMAIL_SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
GMAIL_SMTP_PORT = int(os.getenv("SMTP_PORT") or "465")
GMAIL_SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
GMAIL_SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()

# Auto-select email provider based on what's configured
# Priority: Azure OAuth2 > Gmail
if AZURE_EMAIL_USER and AZURE_CLIENT_ID and AZURE_CLIENT_SECRET and AZURE_TENANT_ID:
    # Use Azure/Office 365 with OAuth2
    EMAIL_HOST = AZURE_EMAIL_HOST or "outlook.office365.com"
    EMAIL_PORT = AZURE_EMAIL_PORT
    EMAIL_USER = AZURE_EMAIL_USER
    EMAIL_PASS = None  # OAuth2 doesn't use password
    SMTP_HOST = AZURE_SMTP_HOST or "smtp.office365.com"
    SMTP_PORT = AZURE_SMTP_PORT or 587
    SMTP_USERNAME = AZURE_EMAIL_USER
    SMTP_PASSWORD = None  # OAuth2 doesn't use password
    EMAIL_PROVIDER = "azure_oauth2"
    # Store OAuth2 credentials
    AZURE_OAUTH2_ENABLED = True
elif AZURE_EMAIL_USER and AZURE_EMAIL_PASS and AZURE_EMAIL_HOST:
    # Use Azure/Office 365 with legacy password (deprecated)
    EMAIL_HOST = AZURE_EMAIL_HOST
    EMAIL_PORT = AZURE_EMAIL_PORT
    EMAIL_USER = AZURE_EMAIL_USER
    EMAIL_PASS = AZURE_EMAIL_PASS
    SMTP_HOST = AZURE_SMTP_HOST or "smtp.office365.com"
    SMTP_PORT = AZURE_SMTP_PORT or 587
    SMTP_USERNAME = AZURE_SMTP_USERNAME or AZURE_EMAIL_USER
    SMTP_PASSWORD = AZURE_SMTP_PASSWORD or AZURE_EMAIL_PASS
    EMAIL_PROVIDER = "azure"
    AZURE_OAUTH2_ENABLED = False
elif GMAIL_EMAIL_USER and GMAIL_EMAIL_PASS and GMAIL_EMAIL_HOST:
    # Use Gmail
    EMAIL_HOST = GMAIL_EMAIL_HOST
    EMAIL_PORT = GMAIL_EMAIL_PORT
    EMAIL_USER = GMAIL_EMAIL_USER
    EMAIL_PASS = GMAIL_EMAIL_PASS
    SMTP_HOST = GMAIL_SMTP_HOST or "smtp.gmail.com"
    SMTP_PORT = GMAIL_SMTP_PORT or 465
    SMTP_USERNAME = GMAIL_SMTP_USERNAME or GMAIL_EMAIL_USER
    SMTP_PASSWORD = GMAIL_SMTP_PASSWORD or GMAIL_EMAIL_PASS
    EMAIL_PROVIDER = "gmail"
    AZURE_OAUTH2_ENABLED = False
else:
    # No email configured
    EMAIL_HOST = None
    EMAIL_PORT = 993
    EMAIL_USER = None
    EMAIL_PASS = None
    SMTP_HOST = None
    SMTP_PORT = 587
    SMTP_USERNAME = None
    SMTP_PASSWORD = None
    EMAIL_PROVIDER = None
    AZURE_OAUTH2_ENABLED = False

EMAIL_POLL_INTERVAL_SECONDS = int(os.getenv("EMAIL_POLL_INTERVAL_SECONDS") or "30")
MAX_INPUT_CHARS = int(os.getenv("MAX_INPUT_CHARS") or "6000")

AUTO_REPLY_TO_PLATFORM = os.getenv("AUTO_REPLY_TO_PLATFORM", "true").lower() in ("1", "true", "yes")