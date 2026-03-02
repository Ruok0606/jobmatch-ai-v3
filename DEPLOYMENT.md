# JobMatch AI v3 — Railway Deployment Guide

## Overview
This guide walks you through deploying JobMatch AI v3 to Railway in ~15 minutes.

**What you need:**
- GitHub account (free tier works)
- Railway account (free tier: $5/month credit + pay-as-you-go)
- ANTHROPIC_API_KEY (from Anthropic dashboard)
- This repo pushed to GitHub

---

## Step 1: Prepare GitHub

### 1a. Push code to GitHub
```bash
# If you haven't already
git init
git add .
git commit -m "initial: jobmatch-ai-v3 ready for deployment"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/jobmatch-ai-v3.git
git push -u origin main
```

### 1b. Verify files exist
Confirm these new files are in your repo:
- ✅ `Dockerfile`
- ✅ `docker-compose.yml`
- ✅ `railway.json`
- ✅ Updated `requirements.txt` (includes gunicorn, psycopg2)
- ✅ Updated `app/config.py` (includes CORS logic)
- ✅ Updated `.env.example`

---

## Step 2: Create Railway Project

### 2a. Go to Railway
1. Visit **https://railway.app** and log in (or sign up)
2. Click **"Create New Project"**
3. Select **"Deploy from GitHub"**

### 2b. Connect GitHub
1. Authorize Railway to access your GitHub
2. Select your **jobmatch-ai-v3** repo

### 2c. Auto-deploy
Railway detects the `Dockerfile` and starts building automatically.
- Wait ~2-3 minutes for the build to complete
- You'll see build logs in the dashboard

---

## Step 3: Add PostgreSQL

### 3a. Add database plugin
1. In your Railway project, click **"+ Add Service"**
2. Select **"PostgreSQL"** (v16)
3. Railway auto-creates the database and connection string

### 3b. Verify connection
Railway automatically sets `DATABASE_URL` env var in your app.
Check it in the "Variables" section of your app settings.

---

## Step 4: Configure Environment Variables

### 4a. Set required variables
In Railway dashboard, go to your app's **Variables** tab and add:

```
ENVIRONMENT=production
ANTHROPIC_API_KEY=sk-ant-...  # YOUR API KEY HERE
LOG_LEVEL=INFO
```

The following are auto-set by Railway:
- `DATABASE_URL` (PostgreSQL connection string)
- `PORT` (auto-assigned, default 8000)

### 4b. Optional variables
```
API_AUTH_KEY=your_secret_key  # If you want API authentication
ENABLE_EMAIL=false
```

---

## Step 5: Deploy

### 5a. Redeploy after env vars
Once you've set env vars, Railway auto-redeploys.
- Watch the deploy logs in the Dashboard
- Status should turn **"✓ Deployed"** when complete

### 5b. Run database migrations
The Dockerfile includes alembic, but you may need to manually run migrations:

1. In Railway, open your **app service**
2. Click **"Runtime"** → **"Bash"** (if available)
3. Run:
   ```bash
   python -m alembic upgrade head
   ```
   (Or it may run automatically on startup)

---

## Step 6: Test

### 6a. Get your app URL
1. In Railway, click your **app service**
2. Copy the **"Public URL"** (looks like `https://jobmatch-abc123.railway.app`)

### 6b. Test health endpoint
```bash
curl https://jobmatch-abc123.railway.app/api/health
# Should return: {"status":"ok"}
```

### 6c. Test frontend
Visit: `https://jobmatch-abc123.railway.app`
Should load your static SPA.

### 6d. Test API docs
Visit: `https://jobmatch-abc123.railway.app/docs`
Should show Swagger UI with all endpoints.

---

## Step 7: Production Checklist

- [ ] Database is PostgreSQL (not SQLite)
- [ ] `ANTHROPIC_API_KEY` is set
- [ ] `ENVIRONMENT=production` is set
- [ ] API health check passes
- [ ] Frontend loads
- [ ] All required environment variables are set
- [ ] CORS origins are updated in `app/config.py` for your domain

---

## Troubleshooting

### Build fails
- Check the build logs in Railway dashboard
- Common: Missing environment variables or Docker syntax error
- Verify `requirements.txt` is valid

### App crashes after deploy
- Check the app logs in Railway dashboard
- Common: Missing `ANTHROPIC_API_KEY` or database connection fails
- Verify `DATABASE_URL` is set by Railway

### Database not initialized
- Run migrations manually:
  ```bash
  python -m alembic upgrade head
  ```

### CORS errors in browser
- Update `CORS_ORIGINS` in `app/config.py` to include your domain
- Or set `ENVIRONMENT=development` temporarily to allow all origins

### Slow deploys
- First deploy takes longer (builds Docker image)
- Subsequent deploys are faster (caches layers)

---

## Update Domain in CORS

Once you have your Railway domain (or custom domain), update `app/config.py`:

```python
@property
def cors_origins(self) -> list:
    if self.is_production:
        return [
            "https://yourdomain.railway.app",
            "https://yourdomain.com",  # if using custom domain
        ]
    return ["*"]
```

Then commit and push to GitHub — Railway will auto-redeploy.

---

## Next Steps

1. **Set up custom domain** (optional)
   - Go to Railway app settings → Domains
   - Add your custom domain

2. **Monitor logs**
   - Railway dashboard → Logs tab
   - Watch for errors or warnings

3. **Scale if needed**
   - Go to app settings → Instance
   - Increase CPU/RAM if needed (free tier: shared)

4. **Add API authentication**
   - Set `API_AUTH_KEY` env var
   - Clients must send `Authorization: Bearer YOUR_KEY` header

---

## Cost

**Railway Free Tier:** $5/month credit
- Includes small PostgreSQL database
- Includes app with 1 shared CPU, 512MB RAM

**Your usage:**
- App: ~$2/month (under $5 credit)
- PostgreSQL: Included in free tier

You're fully covered under the free tier for MVP use.

---

## Support

- Railway docs: https://docs.railway.app
- JobMatch AI issues: Check the project README
- Anthropic API issues: https://support.anthropic.com
