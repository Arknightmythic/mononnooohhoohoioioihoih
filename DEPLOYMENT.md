# Deployment Guide - Google Cloud Run

This guide walks you through deploying the Multikarnal Orchestrator to Google Cloud Run using Cloud Build.

## Prerequisites

1. **Google Cloud CLI (gcloud)** installed and configured
   ```bash
   # Install gcloud CLI: https://cloud.google.com/sdk/docs/install

   # Authenticate
   gcloud auth login

   # Set project
   gcloud config set project bkpm-471513
   ```

2. **Environment Variables**: Ensure you have a `.env` file with all required credentials
   - See README.md for the complete list of environment variables

## Deployment Steps

### Step 1: Initial GCP Setup

Run the setup script to enable required APIs and configure infrastructure:

```bash
chmod +x setup-gcp.sh
./setup-gcp.sh
```

This script will:
- Enable Cloud Build, Cloud Run, Artifact Registry, and Secret Manager APIs
- Create an Artifact Registry repository named "multikarnal" in asia-southeast2
- Grant necessary IAM permissions to Cloud Build service account

**Expected duration**: 2-3 minutes

### Step 2: Create Secrets

Store your sensitive configuration in Google Secret Manager:

```bash
chmod +x create-secrets.sh
./create-secrets.sh
```

This script:
- Reads your `.env` file
- Creates/updates secrets in Secret Manager for each environment variable
- Grants Cloud Run service account access to the secrets

**Important**: Never commit your `.env` file to version control!

### Step 3: Deploy to Cloud Run

Deploy your application using Cloud Build:

```bash
chmod +x deploy.sh
./deploy.sh
```

This script:
- Submits your code to Cloud Build
- Builds a Docker image and pushes to Artifact Registry
- Deploys the image to Cloud Run
- Returns your service URL

**Expected duration**: 5-8 minutes (first deployment)

### Step 4: Verify Deployment

Once deployed, test your service:

```bash
# Health check
curl https://[YOUR-SERVICE-URL]/health

# Expected response:
# {"status":"ok","timestamp":"2025-01-12T..."}
```

## Configuration Details

### Cloud Run Settings

The deployment is configured with:
- **Region**: asia-southeast2 (Jakarta)
- **Memory**: 512Mi
- **CPU**: 1
- **Timeout**: 300 seconds (5 minutes)
- **Min instances**: 1 (keeps service warm for webhook responses)
- **Max instances**: 10
- **Port**: 8000
- **Authentication**: Disabled (allow unauthenticated) - Required for webhooks

### Environment Variables

Non-sensitive environment variables are set directly:
- `AUTO_REPLY_TO_PLATFORM=true`
- `EMAIL_POLL_INTERVAL_SECONDS=30`
- `MAX_INPUT_CHARS=6000`
- `CHATBOT_TIMEOUT_SECONDS=20`

Sensitive values are loaded from Secret Manager.

## Webhook Configuration

After deployment, configure your webhook URLs in Meta Developer Console:

### WhatsApp Business API
- **Webhook URL**: `https://[YOUR-SERVICE-URL]/whatsapp/webhook`
- **Verify Token**: Use the value from your `WHATSAPP_VERIFY_TOKEN` secret

### Instagram Messaging API
- **Webhook URL**: `https://[YOUR-SERVICE-URL]/instagram/webhook`
- **Verify Token**: Use the value from your `INSTAGRAM_VERIFY_TOKEN` secret

## Updating the Deployment

To deploy changes:

```bash
# Make your code changes, then:
./deploy.sh
```

Cloud Build will automatically:
1. Build a new image with your changes
2. Tag with commit SHA and "latest"
3. Deploy to Cloud Run with zero downtime

## Manual Deployment (without scripts)

If you prefer manual deployment:

```bash
# 1. Enable APIs
gcloud services enable cloudbuild.googleapis.com run.googleapis.com artifactregistry.googleapis.com

# 2. Create repository
gcloud artifacts repositories create multikarnal \
    --repository-format=docker \
    --location=asia-southeast2

# 3. Create secrets (repeat for each variable)
echo "your-secret-value" | gcloud secrets create SECRET_NAME --data-file=-

# 4. Deploy
gcloud builds submit --config=cloudbuild.yaml --region=asia-southeast2
```

## Monitoring and Logs

View logs in Google Cloud Console:
```bash
# View logs via CLI
gcloud run services logs read multikarnal-orchestrator \
    --region=asia-southeast2 \
    --limit=50

# Or visit Cloud Console:
# https://console.cloud.google.com/run?project=bkpm-471513
```

## Cost Optimization

Current configuration keeps 1 minimum instance running (~$12/month) to ensure fast webhook response times. To reduce costs:

1. **Remove minimum instances** (but webhooks may time out on cold starts):
   ```yaml
   # In cloudbuild.yaml, remove this line:
   - '--min-instances'
   - '1'
   ```

2. **Reduce memory allocation**:
   ```yaml
   # Change from 512Mi to 256Mi if sufficient:
   - '--memory'
   - '256Mi'
   ```

## Troubleshooting

### Build fails with "permission denied"
- Ensure Cloud Build service account has necessary roles
- Re-run `setup-gcp.sh`

### Service crashes on startup
- Check logs: `gcloud run services logs read multikarnal-orchestrator --region=asia-southeast2`
- Verify all secrets are created: `gcloud secrets list`
- Ensure email credentials are valid (test locally first)

### Webhook verification fails
- Verify tokens in Secret Manager match Meta Developer Console
- Check service is deployed and accessible: `curl https://[SERVICE-URL]/health`

### Email polling not working
- Check IMAP/SMTP credentials in secrets
- Verify EMAIL_HOST and ports are correct
- For Gmail: Use App Password, not account password

## Security Notes

1. **Secrets**: All sensitive data is stored in Secret Manager, never in code or environment variables
2. **Service Account**: Cloud Run uses default compute service account with minimal permissions
3. **HTTPS**: All traffic is encrypted via Google Cloud's load balancer
4. **unauthenticated access**: Required for webhooks, but verify tokens prevent unauthorized access

## Additional Resources

- [Cloud Run Documentation](https://cloud.google.com/run/docs)
- [Cloud Build Documentation](https://cloud.google.com/build/docs)
- [Secret Manager Documentation](https://cloud.google.com/secret-manager/docs)
- [WhatsApp Business API Webhooks](https://developers.facebook.com/docs/whatsapp/cloud-api/webhooks)
- [Instagram Messaging API](https://developers.facebook.com/docs/messenger-platform/instagram)