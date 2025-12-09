#!/bin/bash

# Deploy directly to Cloud Run from local using existing image
# Use this when Cloud Build is stuck or you want to deploy faster

set -e

PROJECT_ID="bkpm-471513"
REGION="asia-southeast2"
SERVICE_NAME="multikanal-orchestrator"

echo "========================================="
echo "Direct Deploy to Cloud Run"
echo "========================================="

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "Error: .env file not found!"
    echo "Please create a .env file with your configuration."
    exit 1
fi

# Load environment variables from .env
echo "Loading environment variables from .env file..."
set -a
source .env
set +a

# Verify gcloud is authenticated
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q "."; then
    echo "Error: Not authenticated with gcloud. Run: gcloud auth login"
    exit 1
fi

# Set project
gcloud config set project $PROJECT_ID

echo ""
echo "Deploying to Cloud Run..."
echo "Using image: asia-southeast2-docker.pkg.dev/$PROJECT_ID/multikarnal/orchestrator:latest"
echo ""

# Deploy directly with gcloud
# Note: Using --clear-secrets and --clear-env-vars to remove ALL previous config
echo "Clearing all existing environment variables and secrets..."
gcloud run deploy $SERVICE_NAME \
    --image=asia-southeast2-docker.pkg.dev/$PROJECT_ID/multikarnal/orchestrator:latest \
    --region=$REGION \
    --platform=managed \
    --allow-unauthenticated \
    --port=8000 \
    --memory=512Mi \
    --cpu=2 \
    --timeout=3600 \
    --max-instances=5 \
    --min-instances=1 \
    --set-env-vars="CHATBOT_URL=${CHATBOT_URL},CHATBOT_API_KEY=${CHATBOT_API_KEY},CHATBOT_TIMEOUT_SECONDS=3600,GEMINI_API_KEY=${GEMINI_API_KEY},INSTAGRAM_PAGE_ACCESS_TOKEN=${INSTAGRAM_PAGE_ACCESS_TOKEN},INSTAGRAM_CHATBOT_ID=${INSTAGRAM_CHATBOT_ID},INSTAGRAM_VERIFY_TOKEN=${INSTAGRAM_VERIFY_TOKEN},WHATSAPP_ACCESS_TOKEN=${WHATSAPP_ACCESS_TOKEN},WHATSAPP_PHONE_NUMBER_ID=${WHATSAPP_PHONE_NUMBER_ID},WHATSAPP_VERIFY_TOKEN=${WHATSAPP_VERIFY_TOKEN},EMAIL_HOST=${EMAIL_HOST},EMAIL_PORT=${EMAIL_PORT},EMAIL_USER=${EMAIL_USER},EMAIL_PASS=${EMAIL_PASS},SMTP_HOST=${SMTP_HOST},SMTP_PORT=${SMTP_PORT},SMTP_USERNAME=${SMTP_USERNAME},SMTP_PASSWORD=${SMTP_PASSWORD},AZURE_EMAIL_HOST=${AZURE_EMAIL_HOST},AZURE_EMAIL_PORT=${AZURE_EMAIL_PORT},AZURE_EMAIL_USER=${AZURE_EMAIL_USER},AZURE_EMAIL_PASS=${AZURE_EMAIL_PASS},AZURE_SMTP_HOST=${AZURE_SMTP_HOST},AZURE_SMTP_PORT=${AZURE_SMTP_PORT},AZURE_SMTP_USERNAME=${AZURE_SMTP_USERNAME},AZURE_SMTP_PASSWORD=${AZURE_SMTP_PASSWORD},AUTO_REPLY_TO_PLATFORM=true,EMAIL_POLL_INTERVAL_SECONDS=30,MAX_INPUT_CHARS=6000"

echo ""
echo "========================================="
echo "Deployment Complete!"
echo "========================================="
echo ""

# Get service URL
SERVICE_URL=$(gcloud run services describe $SERVICE_NAME \
    --region=$REGION \
    --project=$PROJECT_ID \
    --format="value(status.url)")

echo "Service deployed at: $SERVICE_URL"
echo ""
echo "Test the health endpoint:"
echo "  curl $SERVICE_URL/health"
echo ""
echo "Webhook URLs for Meta platforms:"
echo "  WhatsApp: $SERVICE_URL/whatsapp/webhook"
echo "  Instagram: $SERVICE_URL/instagram/webhook"
echo ""
