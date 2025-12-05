#!/bin/bash

# Delete all secrets from Google Secret Manager
# Use this script to clean up if you previously created secrets but now using env vars

set -e

PROJECT_ID="bkpm-471513"

echo "========================================="
echo "Delete All Secrets from Secret Manager"
echo "========================================="

# Check if Secret Manager API is enabled
if ! gcloud services list --enabled --project=$PROJECT_ID 2>/dev/null | grep -q secretmanager.googleapis.com; then
    echo "Secret Manager API is not enabled. Nothing to delete."
    exit 0
fi

# List all secrets
echo ""
echo "Fetching list of secrets..."
SECRETS=$(gcloud secrets list --project=$PROJECT_ID --format="value(name)" 2>/dev/null || echo "")

if [ -z "$SECRETS" ]; then
    echo "No secrets found in project $PROJECT_ID"
    exit 0
fi

# Show what will be deleted
echo ""
echo "Found the following secrets:"
echo "$SECRETS" | while read secret; do
    echo "  - $secret"
done

# Count secrets
SECRET_COUNT=$(echo "$SECRETS" | wc -l | tr -d ' ')
echo ""
echo "Total: $SECRET_COUNT secret(s)"

# Confirm deletion
echo ""
read -p "Are you sure you want to delete ALL secrets? (yes/no): " CONFIRM

if [ "$CONFIRM" != "yes" ]; then
    echo "Deletion cancelled."
    exit 0
fi

# Delete each secret
echo ""
echo "Deleting secrets..."
echo "$SECRETS" | while read secret; do
    if [ -n "$secret" ]; then
        echo "  Deleting: $secret"
        gcloud secrets delete "$secret" \
            --project=$PROJECT_ID \
            --quiet
    fi
done

echo ""
echo "========================================="
echo "All secrets deleted successfully!"
echo "========================================="
echo ""
echo "Optional: You can also disable Secret Manager API to save costs:"
echo "  gcloud services disable secretmanager.googleapis.com --project=$PROJECT_ID"
echo ""
