#!/bin/bash

# Google Cloud Setup Script for Multikarnal Orchestrator
# This script enables necessary APIs and sets up infrastructure for Cloud Run deployment

set -e

PROJECT_ID="bkpm-471513"
REGION="asia-southeast2"
REPOSITORY_NAME="multikarnal"

echo "========================================="
echo "Setting up GCP Project: $PROJECT_ID"
echo "========================================="

# Set the project
echo "Setting active project..."
gcloud config set project $PROJECT_ID

# Enable required APIs
echo ""
echo "Enabling required Google Cloud APIs..."
gcloud services enable \
    cloudbuild.googleapis.com \
    run.googleapis.com \
    artifactregistry.googleapis.com \
    --project=$PROJECT_ID

echo ""
echo "Waiting for APIs to be fully enabled (30 seconds)..."
sleep 30

# Create Artifact Registry repository
echo ""
echo "Creating Artifact Registry repository..."
if gcloud artifacts repositories describe $REPOSITORY_NAME \
    --location=$REGION \
    --project=$PROJECT_ID &>/dev/null; then
    echo "Repository '$REPOSITORY_NAME' already exists."
else
    gcloud artifacts repositories create $REPOSITORY_NAME \
        --repository-format=docker \
        --location=$REGION \
        --description="Docker repository for Multikarnal Orchestrator" \
        --project=$PROJECT_ID
    echo "Repository created successfully."
fi

# Grant Cloud Build permissions
echo ""
echo "Granting Cloud Build permissions..."
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format="value(projectNumber)")
CLOUD_BUILD_SA="${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com"

# Grant Cloud Run Admin role
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:${CLOUD_BUILD_SA}" \
    --role="roles/run.admin" \
    --condition=None \
    --no-user-output-enabled

# Grant Service Account User role
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:${CLOUD_BUILD_SA}" \
    --role="roles/iam.serviceAccountUser" \
    --condition=None \
    --no-user-output-enabled

echo ""
echo "========================================="
echo "GCP Setup Complete!"
echo "========================================="
echo ""
echo "Next steps:"
echo "1. Ensure your .env file is configured with all credentials"
echo "2. Deploy using Cloud Build (run: ./deploy.sh)"
echo ""