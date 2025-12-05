# Quick Start - Deploy to Cloud Run

## TL;DR - Two Commands to Deploy

```bash
# 1. Setup GCP infrastructure (run once)
./setup-gcp.sh

# 2. Deploy to Cloud Run (run whenever you update)
./deploy.sh
```

## Before You Start

Make sure you have:
1. **gcloud CLI installed**: https://cloud.google.com/sdk/docs/install
2. **Authenticated**: `gcloud auth login`
3. **.env file created** with all your credentials (see README.md)

## What Each Script Does

### `setup-gcp.sh`
- Enables Cloud Build, Cloud Run, and Artifact Registry APIs
- Creates Docker repository in asia-southeast2
- Sets up IAM permissions
- **Run once** per project

### `deploy.sh`
- Reads environment variables from your `.env` file
- Builds Docker image via Cloud Build
- Pushes to Artifact Registry
- Deploys to Cloud Run with environment variables
- **Run whenever** you update code or credentials

## Your Service URLs

After deployment, you'll get:
- **Service URL**: `https://multikarnal-orchestrator-[hash]-as.a.run.app`
- **Health**: `[SERVICE-URL]/health`
- **WhatsApp webhook**: `[SERVICE-URL]/whatsapp/webhook`
- **Instagram webhook**: `[SERVICE-URL]/instagram/webhook`

## Next Steps After Deployment

1. **Test health endpoint**:
   ```bash
   curl [YOUR-SERVICE-URL]/health
   ```

2. **Configure Meta Webhooks**:
   - Go to Meta Developer Console
   - Add webhook URLs (see above)
   - Use verify tokens from your `.env` file

3. **Monitor logs**:
   ```bash
   gcloud run services logs read multikarnal-orchestrator --region=asia-southeast2
   ```

## Where to See Environment Variables

After deployment, you can view/edit environment variables in Cloud Console:

1. Go to: https://console.cloud.google.com/run?project=bkpm-471513
2. Click on `multikarnal-orchestrator` service
3. Click **"EDIT & DEPLOY NEW REVISION"**
4. Scroll to **"Variables & Secrets"** tab
5. You'll see all environment variables listed

**Note**: Environment variables are visible in the console. For production, consider using Secret Manager for sensitive values.

## Troubleshooting

**Scripts won't run?**
```bash
chmod +x setup-gcp.sh deploy.sh
```

**Build fails?**
- Check you're authenticated: `gcloud auth list`
- Verify project ID: `gcloud config get-value project`
- Ensure .env file exists: `ls -la .env`
- Re-run setup: `./setup-gcp.sh`

**Environment variables not loading?**
- Check your .env file has all required variables
- Run deployment again: `./deploy.sh`

**Need more details?**
- See `DEPLOYMENT.md` for comprehensive guide
- Check logs: `gcloud run services logs read multikarnal-orchestrator --region=asia-southeast2`

## Project Details

- **Project ID**: bkpm-471513
- **Region**: asia-southeast2 (Jakarta)
- **Repository**: multikarnal
- **Service Name**: multikarnal-orchestrator