#!/bin/bash

# Deploy Multikarnal Orchestrator to Cloud Run using Cloud Build

set -e

PROJECT_ID="bkpm-471513"
REGION="asia-southeast2"

echo "========================================="
echo "Deploying to Cloud Run via Cloud Build"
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
echo "Submitting build to Cloud Build..."
echo "This will build the Docker image and deploy to Cloud Run."
echo ""

# Submit build with substitutions from .env
gcloud builds submit \
    --config=cloudbuild.yaml \
    --region=$REGION \
    --project=$PROJECT_ID \
    --substitutions="\
_CHATBOT_URL=${CHATBOT_URL},\
_CHATBOT_API_KEY=${CHATBOT_API_KEY},\
_FEEDBACK_API_URL=${FEEDBACK_API_URL}\
_FEEDBACK_API_KEY=${FEEDBACK_API_KEY}\
_INSTAGRAM_PAGE_ACCESS_TOKEN=${INSTAGRAM_PAGE_ACCESS_TOKEN},\
_INSTAGRAM_CHATBOT_ID=${INSTAGRAM_CHATBOT_ID},\
_INSTAGRAM_VERIFY_TOKEN=${INSTAGRAM_VERIFY_TOKEN},\
_WHATSAPP_ACCESS_TOKEN=${WHATSAPP_ACCESS_TOKEN},\
_WHATSAPP_PHONE_NUMBER_ID=${WHATSAPP_PHONE_NUMBER_ID},\
_WHATSAPP_VERIFY_TOKEN=${WHATSAPP_VERIFY_TOKEN},\
_EMAIL_HOST=${EMAIL_HOST},\
_EMAIL_PORT=${EMAIL_PORT},\
_EMAIL_USER=${EMAIL_USER},\
_EMAIL_PASS=${EMAIL_PASS},\
_SMTP_HOST=${SMTP_HOST},\
_SMTP_PORT=${SMTP_PORT},\
_SMTP_USERNAME=${SMTP_USERNAME},\
_SMTP_PASSWORD=${SMTP_PASSWORD},\
_AZURE_EMAIL_HOST=${AZURE_EMAIL_HOST},\
_AZURE_EMAIL_PORT=${AZURE_EMAIL_PORT},\
_AZURE_EMAIL_USER=${AZURE_EMAIL_USER},\
_AZURE_EMAIL_PASS=${AZURE_EMAIL_PASS},\
_AZURE_SMTP_HOST=${AZURE_SMTP_HOST},\
_AZURE_SMTP_PORT=${AZURE_SMTP_PORT},\
_AZURE_SMTP_USERNAME=${AZURE_SMTP_USERNAME},\
_AZURE_SMTP_PASSWORD=${AZURE_SMTP_PASSWORD}"

echo ""
echo "========================================="
echo "Deployment Complete!"
echo "========================================="
echo ""
echo "Getting service URL..."
SERVICE_URL=$(gcloud run services describe multikarnal-orchestrator \
    --region=$REGION \
    --project=$PROJECT_ID \
    --format="value(status.url)")

echo ""
echo "Service deployed at: $SERVICE_URL"
echo ""
echo "Test the health endpoint:"
echo "  curl $SERVICE_URL/health"
echo ""
echo "Webhook URLs for Meta platforms:"
echo "  WhatsApp: $SERVICE_URL/whatsapp/webhook"
echo "  Instagram: $SERVICE_URL/instagram/webhook"
echo ""