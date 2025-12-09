#!/bin/bash

# ⚠️ DEPRECATED: This script is no longer needed
# The deployment now uses environment variables directly instead of Secret Manager
# See deploy.sh for the new approach
#
# If you previously created secrets and want to delete them, run: ./delete-secrets.sh

echo "⚠️  WARNING: This script is deprecated!"
echo ""
echo "The deployment now uses Cloud Run environment variables directly."
echo "You don't need to create secrets in Secret Manager."
echo ""
echo "If you have existing secrets you want to delete, run:"
echo "  ./delete-secrets.sh"
echo ""
exit 1

# Create secrets in Google Secret Manager from .env file
# This script reads your .env file and creates secrets for Cloud Run

set -e

PROJECT_ID="bkpm-471513"

echo "========================================="
echo "Creating Secrets in Secret Manager"
echo "========================================="

if [ ! -f ".env" ]; then
    echo "Error: .env file not found!"
    echo "Please create a .env file with your configuration."
    exit 1
fi

# Source the .env file
set -a
source .env
set +a

# Function to create or update secret
create_or_update_secret() {
    local secret_name=$1
    local secret_value=$2

    if [ -z "$secret_value" ]; then
        echo "Skipping $secret_name (empty value)"
        return
    fi

    echo "Processing $secret_name..."

    # Check if secret exists
    if gcloud secrets describe $secret_name --project=$PROJECT_ID &>/dev/null; then
        # Update existing secret
        echo "$secret_value" | gcloud secrets versions add $secret_name \
            --data-file=- \
            --project=$PROJECT_ID
        echo "  Updated existing secret: $secret_name"
    else
        # Create new secret
        echo "$secret_value" | gcloud secrets create $secret_name \
            --data-file=- \
            --replication-policy="automatic" \
            --project=$PROJECT_ID
        echo "  Created new secret: $secret_name"
    fi
}

# Create secrets from environment variables
echo ""
echo "Creating/updating secrets..."
echo ""

create_or_update_secret "CHATBOT_URL" "$CHATBOT_URL"
create_or_update_secret "CHATBOT_API_KEY" "$CHATBOT_API_KEY"
create_or_update_secret "INSTAGRAM_PAGE_ACCESS_TOKEN" "$INSTAGRAM_PAGE_ACCESS_TOKEN"
create_or_update_secret "INSTAGRAM_CHATBOT_ID" "$INSTAGRAM_CHATBOT_ID"
create_or_update_secret "INSTAGRAM_VERIFY_TOKEN" "$INSTAGRAM_VERIFY_TOKEN"
create_or_update_secret "WHATSAPP_ACCESS_TOKEN" "$WHATSAPP_ACCESS_TOKEN"
create_or_update_secret "WHATSAPP_PHONE_NUMBER_ID" "$WHATSAPP_PHONE_NUMBER_ID"
create_or_update_secret "WHATSAPP_VERIFY_TOKEN" "$WHATSAPP_VERIFY_TOKEN"
create_or_update_secret "EMAIL_HOST" "$EMAIL_HOST"
create_or_update_secret "EMAIL_PORT" "$EMAIL_PORT"
create_or_update_secret "EMAIL_USER" "$EMAIL_USER"
create_or_update_secret "EMAIL_PASS" "$EMAIL_PASS"
create_or_update_secret "SMTP_HOST" "$SMTP_HOST"
create_or_update_secret "SMTP_PORT" "$SMTP_PORT"

# Grant Cloud Run service account access to secrets
echo ""
echo "Granting Cloud Run access to secrets..."
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format="value(projectNumber)")
CLOUD_RUN_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:${CLOUD_RUN_SA}" \
    --role="roles/secretmanager.secretAccessor" \
    --condition=None \
    --no-user-output-enabled

echo ""
echo "========================================="
echo "Secrets created successfully!"
echo "========================================="
echo ""
echo "You can now deploy using: ./deploy.sh"
echo ""