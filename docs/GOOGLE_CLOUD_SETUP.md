# Google Cloud OAuth 2.0 & Gemini API Setup Guide

Follow these exact manual steps to connect your real personal Gmail account and Google Gemini API to **Smart Email Assistant**.

> Never commit your `backend/.env` file or share your Client Secret or API keys.

---

## 1. Create a Google Cloud Project

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project selector dropdown in the top bar and choose **New Project**.
3. Name it `Smart Email Assistant` (or any preferred name) and click **Create**.
4. Wait a few seconds and select the newly created project in the top bar.

## 2. Enable the Gmail API

1. In the left menu, navigate to **APIs & Services → Library**.
2. Search for **Gmail API**.
3. Open **Gmail API** and click **Enable**.

## 3. Configure the Google OAuth Consent Screen

1. Go to **Google Auth Platform → Overview** (or **APIs & Services → OAuth consent screen**).
2. Click **Get Started** (or configure):
   - **App name**: `Smart Email Assistant`
   - **User support email**: select your personal Gmail address
   - **Audience**: choose **External** (for personal `@gmail.com` accounts)
   - **Developer contact email**: enter your personal email address
3. Click **Save and Continue** / **Create**.
4. Under **Data Access / Scopes**, add the minimum scopes used by the application:
   - `https://www.googleapis.com/auth/userinfo.email`
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/gmail.send` *(requested separately only when you enable sending)*

## 4. Add OAuth Test Users

While your Google OAuth app is in **Testing** mode (recommended for free personal use without Google verification):

1. Go to **Google Auth Platform → Audience** (or **OAuth consent screen → Test users**).
2. Click **+ Add users**.
3. Enter the exact personal Gmail address(es) you plan to connect (e.g. `yourname@gmail.com`) and click **Save**.

> Without adding your Gmail address as a Test User, Google will display an `Error 403: access_denied` screen during login.

## 5. Create OAuth 2.0 Web Application Credentials

1. Go to **Google Auth Platform → Clients** (or **APIs & Services → Credentials**).
2. Click **+ Create Client** (or **+ Create Credentials → OAuth client ID**).
3. Set **Application type** to **Web application**.
4. Set **Name** to `Smart Email Assistant Local Web`.

## 6. Configure Authorized Redirect URIs

Inside the OAuth Client settings:

1. Under **Authorized JavaScript origins**, add:
   - `http://localhost:5173`
   - `http://localhost:8000`
2. Under **Authorized redirect URIs**, add the **exact** backend callback URL implemented in `backend/app/api/routes/accounts.py`:
   - `http://localhost:8000/api/accounts/gmail/callback`
3. Click **Create**.

## 7. Copy Your Google Client ID and Client Secret

1. Copy the generated **Client ID** (`...apps.googleusercontent.com`) and **Client Secret** (`GOCSPX-...`).
2. Store them only in `SmartEmailAssistant/backend/.env` (never in `frontend/`).

## 8. Generate a Free-Tier Gemini API Key

1. Open [Google AI Studio — API Keys](https://aistudio.google.com/apikey).
2. Sign in with your Google account and click **Create API key**.
3. Select your Google Cloud project (or let AI Studio create one) and copy the generated key (`AIza...`).
4. Smart Email Assistant defaults to `GEMINI_MODEL=gemini-3.8-flash` (which supports Google's Gemini Developer API Free Tier and can be changed anytime via `GEMINI_MODEL` in `backend/.env`).

## 9. Configure `backend/.env`

Create `SmartEmailAssistant/backend/.env` from `.env.example`:

```powershell
cd SmartEmailAssistant
Copy-Item .env.example backend\.env
```

Generate secure random values for `JWT_SECRET` and `TOKEN_ENCRYPTION_KEY`:

```powershell
.\backend\.venv\Scripts\python.exe -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(48))"
.\backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print('TOKEN_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

Edit `SmartEmailAssistant/backend/.env` with your real values:

```env
FRONTEND_URL=http://localhost:5173
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
JWT_SECRET=<paste-generated-jwt-secret>
TOKEN_ENCRYPTION_KEY=<paste-generated-fernet-key>
DATABASE_URL=sqlite:///./smart_email_assistant.db

AI_PROVIDER=gemini
GEMINI_API_KEY=<paste-your-google-ai-studio-key>
GEMINI_MODEL=gemini-3.8-flash

GOOGLE_CLIENT_ID=<paste-your-google-client-id>
GOOGLE_CLIENT_SECRET=<paste-your-google-client-secret>
GOOGLE_REDIRECT_URI=http://localhost:8000/api/accounts/gmail/callback

ALLOW_MOCK_MODE=false
```

## 10. Restart Backend and Frontend

**Terminal 1 — Backend (`http://localhost:8000`):**
```powershell
cd SmartEmailAssistant\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (`http://localhost:5173`):**
```powershell
cd SmartEmailAssistant\frontend
npm.cmd run dev
```

Then open **http://localhost:5173**, go to **Settings**, click **Test Gemini Connection**, and click **Connect Gmail Account (Read-Only)** to authorize your real Gmail inbox!
