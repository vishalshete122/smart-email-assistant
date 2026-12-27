# Smart Email Assistant

**An AI-powered full-stack email productivity, outreach, and inbox management platform built with React, TypeScript, FastAPI, SQLAlchemy, Gmail API (OAuth 2.0), and Google Gemini API.**

Smart Email Assistant unifies AI cold email outreach, public company & contact discovery, intelligent inbox triage, context-aware professional reply drafting, and automated follow-up tracking in one modern SaaS workspace—engineered with strict human-in-the-loop approval gates, encrypted OAuth token storage, prompt-injection defense, and SQLite WAL concurrency safety.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Core Features](#core-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Local Installation & Setup](#local-installation--setup)
- [API & Environment Configuration](#api--environment-configuration)
- [Optional Mock / Demo Mode](#optional-mock--demo-mode)
- [Screenshots](#screenshots)
- [REST API Overview](#rest-api-overview)
- [Security & Privacy Architecture](#security--privacy-architecture)
- [Testing & Quality Verification](#testing--quality-verification)
- [Known Limitations & Roadmap](#known-limitations--roadmap)

---

## Project Overview

Professionals, freelancers, job seekers, students, and founders spend hours triaging noisy inboxes, drafting tailored replies, researching organizations, writing personalized outreach, and remembering to follow up.

**Smart Email Assistant** solves this through five integrated AI agent workflows coordinated by a modular backend orchestrator:

- **Real-integration-first design**: Connects directly to personal Gmail accounts via Google OAuth 2.0 and uses the official Google Gemini API (`google-genai`) by default. Never silently substitutes fake AI outputs when live credentials fail.
- **Human-in-the-loop safety**: Every outbound cold email, reply, and follow-up requires explicit user approval before transmission.
- **Safe portfolio demonstrations**: Includes an opt-in Developer Mock Mode (`ALLOW_MOCK_MODE=true`) for offline testing and UI walkthroughs without connecting a live mailbox or spending API quota.

---

## Core Features

### 1. AI Cold Email Outreach Agent (`AI Outreach`)
- Generates personalized outreach grounded in your saved professional profile (headline, skills, bio, target roles, resume summary), company context, objective, and selected tone.
- Complete draft lifecycle: edit subject/body, regenerate, save, approve, reject, and send through Gmail API.
- Built-in safeguards: mandatory approval enforcement, configurable daily sending cap (default `25/day`), 24-hour/campaign duplicate-send prevention, and automatic opt-out/bounce suppression.

### 2. Company & Contact Discovery (`Company Discovery`)
- Discovers real organizations via free public hiring APIs (**Remotive** and **Arbeitnow**), an SSRF-protected **Official Website Public Contact Inspector**, and user-authorized contact list imports.
- Displays transparent source URLs and honest verification states (`publicly_listed`, `format_checked`, `unverified`, `invalid`, `opted_out`).
- **Never fabricates or guesses email addresses** when no public email is listed.

### 3. Smart Inbox Management Agent (`Smart Inbox`)
- Syncs real Gmail conversations via OAuth 2.0 (`gmail.readonly` minimum scope) with cursor pagination, search, category filters, and full conversation thread viewing.
- Prevents duplicate message ingestion (`UniqueConstraint` on `email_account_id` + `provider_message_id`).
- Classifies incoming messages into `IMPORTANT`, `NORMAL`, `LOW_PRIORITY`, and `SUSPICIOUS` with priority scores and concise AI summaries.
- Protects against prompt injection and phishing using `<untrusted_*>` delimiters, deterministic security flags, HTML sanitization, and never auto-deletes emails.

### 4. AI Professional Reply Generator (`AI Reply Assistant`)
- Expands brief natural-language hints (e.g., *"Need until Monday; politely explain"*) into polished, context-grounded replies without inventing commitments, prices, or dates.
- Supports 5 tones (`professional`, `friendly`, `formal`, `concise`, `detailed`) plus grammar fix, rewrite, shorten, expand, copy, edit, and approval-gated threaded Gmail replies (`In-Reply-To`, `References`, and `threadId`).

### 5. Follow-up & Email Tracking Agent (`Follow-ups`)
- Schedules follow-ups after outbound emails, flags overdue items, drafts polite follow-up messages, and **automatically cancels follow-ups when an inbound reply arrives**.
- Automatically detects delivery bounces (`mailer-daemon`) and opt-out replies to suppress future outreach.
- Never auto-sends without explicit user permission.

### 6. Modular AI Agent Orchestrator & Unified Dashboard
- Persistent 9-view dark/light responsive dashboard (**Dashboard, AI Outreach, Company Discovery, Smart Inbox, AI Reply Assistant, Follow-ups, Email Analytics, Profile, Settings**) plus an interactive **AI Agent** drawer.
- Separates AI reasoning (9 structured tools via Gemini function calling) from server-side permission verification and execution.
- Analytics charts powered by Recharts (`Total Sent`, `Replies Received`, `Pending Follow-ups`, `Important Inbox Emails`, 7-day outreach activity, funnel metrics, and sanitized audit logs).

---

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Tailwind UI<br/>(Vite, Recharts, Lucide)"] -->|REST JSON + Bearer JWT| API["FastAPI Backend<br/>(CORS, Rate Limit, Log Redaction)"]
    API --> SVC["Domain Services &<br/>Agent Orchestrator (9 Tools)"]
    SVC --> DB["SQLAlchemy 2.0<br/>(SQLite WAL / PostgreSQL)"]
    SVC --> AI["Modular AI Provider Interface<br/>(GeminiAIProvider / Opt-in Mock)"]
    SVC --> MAIL["Modular Email Provider Interface<br/>(Gmail OAuth 2.0 / MS Graph Ready)"]
    SVC --> DISC["Public Discovery Sources<br/>(Remotive, Arbeitnow, SSRF-Safe Inspector)"]
    SCHED["Async Background Scheduler<br/>(Thread-Offloaded Short Transactions)"] --> SVC
```

### Key Engineering Decisions
- **Decoupled SQLite WAL Concurrency Pipeline**: External Gmail API and Gemini AI HTTP calls never run inside open SQLite write transactions. Inbox sync executes in four isolated phases—(1) token check + Gmail fetch, (2) atomic batch storage (`10` messages/batch) with bulk dedup and bounded exponential-backoff retry, (3) out-of-transaction Gemini classification with short per-item commits, and (4) post-sync reply detection + audit logging—protected by per-account non-blocking sync locks (`HTTP 409` on overlap) and serialized token refresh locks.
- **Zero-Schema-Drift Fresh Installs**: `init_db()` automatically enables persistent SQLite WAL mode, creates all 13 ORM tables (`users`, `user_profiles`, `email_accounts`, `email_threads`, `inbox_messages`, `companies`, `contacts`, `campaigns`, `outreach_emails`, `reply_drafts`, `follow_ups`, `suppressed_recipients`, `audit_logs`), and runs non-destructive column checks on startup.
- **Database Portability**: Developed locally on SQLite (`sqlite:///./smart_email_assistant.db`) using standard SQLAlchemy 2.0 models compatible with PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`).

### Repository Structure

```text
SmartEmailAssistant/
├── .env.example                 # Safe environment template (placeholders only)
├── .gitignore                   # Excludes .env, DB/WAL files, keys, logs, venv, node_modules
├── README.md
├── docs/
│   ├── GOOGLE_CLOUD_SETUP.md    # Step-by-step Gmail OAuth 2.0 & Gemini API setup guide
│   ├── architecture/
│   │   ├── system-overview.md
│   │   ├── database-schema.md
│   │   ├── security-and-privacy.md
│   │   └── progress-checklist.md
│   └── diagrams/
│       └── architecture-diagrams.md
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py              # FastAPI app, middleware, log redaction, lifespan
│   │   ├── api/                 # Bearer auth deps & 10 REST route modules
│   │   ├── agents/              # 9 structured tools + AgentOrchestrator
│   │   ├── core/                # Config, scrypt/JWT/Fernet crypto, locks, rate limit, audit
│   │   ├── database/            # SQLite WAL engine, bounded retry, safe sessions, init_db
│   │   ├── integrations/        # Gemini/Mock AI, Gmail/MS Graph/Mock mail, public discovery
│   │   ├── models/              # 13 SQLAlchemy 2.0 ORM models
│   │   ├── schemas/             # Pydantic v2 request/response schemas
│   │   ├── services/            # Business logic & background maintenance scheduler
│   │   └── utils/               # HTML sanitizer, prompt-injection defense, email checks
│   └── tests/                   # 25 automated pytest security, integration & concurrency tests
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── vitest.config.ts
    ├── tailwind.config.js
    └── src/
        ├── components/          # Reusable UI primitives + SafeEmailViewer
        ├── context/             # AuthContext, ThemeContext, ToastContext
        ├── hooks/               # useAsync hook
        ├── layouts/             # Persistent 9-item Sidebar + Topbar + AI Agent Drawer
        ├── pages/               # 10 full application views
        ├── services/            # Typed REST API client
        ├── types/               # Shared TypeScript interfaces
        └── __tests__/           # Vitest + React Testing Library UI tests
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS, Lucide React, Recharts |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, HTTPX |
| **Database** | SQLAlchemy 2.0, SQLite (WAL mode + `busy_timeout=30000ms`), PostgreSQL-ready |
| **AI Integration** | Official Google Gemini SDK (`google-genai`, configurable model defaulting to `gemini-3.8-flash`), structured JSON outputs & function calling |
| **Email Integration** | Gmail REST API + Google OAuth 2.0 (minimum scopes + incremental send permission), Microsoft Graph architecture-ready |
| **Security** | Salted `scrypt` password hashing, HS256 JWT with revocation (`jti`), Fernet symmetric token encryption, sliding-window rate limiter, SSRF URL validator |
| **Testing** | Pytest, FastAPI TestClient, Vitest, React Testing Library |

---

## Local Installation & Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**

### 1. Clone the Repository

```bash
git clone <your-repository-url>
cd SmartEmailAssistant
```

### 2. Create Local Environment File

**macOS / Linux:**
```bash
cp .env.example backend/.env
```

**Windows PowerShell:**
```powershell
Copy-Item .env.example backend\.env
```

Generate fresh local security keys and paste them into `backend/.env`:
```bash
python -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('TOKEN_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

### 3. Install & Start the Backend

On first startup, the backend automatically creates a fresh `backend/smart_email_assistant.db` with all 13 tables and enables SQLite WAL mode.

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Windows PowerShell:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Backend API: `http://127.0.0.1:8000`
- Interactive Swagger Docs: `http://127.0.0.1:8000/docs`
- Health Endpoint: `http://127.0.0.1:8000/api/health`

### 4. Install & Start the Frontend

In a second terminal:

**macOS / Linux:**
```bash
cd frontend
npm install
npm run dev
```

**Windows PowerShell:**
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

- Frontend Dashboard: `http://localhost:5173` (automatically proxies `/api/*` to `http://127.0.0.1:8000`).

---

## API & Environment Configuration

### Configure Real Gemini API & Gmail OAuth 2.0

Follow the complete step-by-step walkthrough in [`docs/GOOGLE_CLOUD_SETUP.md`](docs/GOOGLE_CLOUD_SETUP.md):

1. **Google Gemini API Key**: Create a free-tier API key at [Google AI Studio](https://aistudio.google.com/apikey) and set `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`, default `gemini-3.8-flash`) in `backend/.env`.
2. **Google Cloud Gmail OAuth 2.0**:
   - Create a Google Cloud Project and enable the **Gmail API**.
   - Configure the OAuth Consent Screen (**External** for personal `@gmail.com` accounts) and add your Gmail address under **Test users**.
   - Create an **OAuth 2.0 Web Application Client** with Authorized Redirect URI:
     ```text
     http://localhost:8000/api/accounts/gmail/callback
     ```
   - Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env`.
   - Restart the backend, open **Settings**, test the Gemini connection, and click **Connect Gmail Account (Read-Only)**. When ready to send approved emails, click **Enable Gmail Sending** to authorize the incremental `gmail.send` scope.

### Key Environment Variables

| Variable | Default | Description |
|---|---|---|
| `JWT_SECRET` | *(required)* | Secret key signing user authentication JWTs |
| `TOKEN_ENCRYPTION_KEY` | *(required)* | Fernet key encrypting Gmail OAuth tokens at rest |
| `DATABASE_URL` | `sqlite:///./smart_email_assistant.db` | SQLite path or PostgreSQL SQLAlchemy URL |
| `AI_PROVIDER` | `gemini` | `gemini` (default) or `mock` (requires `ALLOW_MOCK_MODE=true`) |
| `GEMINI_API_KEY` | *(required for live AI)* | Google AI Studio API key |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Any supported Gemini model available to your key |
| `GOOGLE_CLIENT_ID` | *(required for Gmail)* | Google Cloud OAuth 2.0 Web Client ID |
| `GOOGLE_CLIENT_SECRET` | *(required for Gmail)* | Google Cloud OAuth 2.0 Web Client Secret |
| `GOOGLE_REDIRECT_URI` | `http://localhost:8000/api/accounts/gmail/callback` | Must exactly match Google Cloud Console |
| `ALLOW_MOCK_MODE` | `false` | Set `true` only for offline developer/portfolio demos |
| `DAILY_OUTREACH_SEND_LIMIT` | `25` | Per-user daily outbound outreach guardrail |

---

## Optional Mock / Demo Mode

Want to explore the full UI and AI workflows locally without configuring Gmail OAuth or a Gemini API key? Set these two values in `backend/.env` and restart the backend:

```env
ALLOW_MOCK_MODE=true
AI_PROVIDER=mock
```

In Mock Mode, you can connect a simulated RFC 2606 `.example.com` mailbox from **Settings**, test inbox classification, AI reply drafting, follow-ups, and outreach previews completely offline, and zero real emails are ever sent. Demo records are tagged (`is_demo=true`) and automatically excluded when you switch back to production mode (`ALLOW_MOCK_MODE=false`).

---

## Screenshots

> Add sanitized screenshots (using Mock Mode or blurred test data—never real personal emails) to `docs/screenshots/` and link them below for your GitHub portfolio showcase.

| View | Description | Preview |
|---|---|---|
| **Dashboard & Analytics** | Real-time KPI cards, 7-day outreach activity chart, quick actions, and Gmail connection status | `docs/screenshots/dashboard.png` *(add image)* |
| **Smart Inbox & AI Triage** | Category filters (`IMPORTANT`, `NORMAL`, `LOW_PRIORITY`, `SUSPICIOUS`), AI summaries, and thread viewer | `docs/screenshots/smart-inbox.png` *(add image)* |
| **AI Reply Assistant** | Context-aware reply generation from brief user hints with tone controls and approval workflow | `docs/screenshots/reply-assistant.png` *(add image)* |
| **AI Cold Email Outreach** | Personalized campaign drafting, edit/regenerate controls, and approval-gated sending | `docs/screenshots/outreach.png` *(add image)* |
| **Settings & OAuth Controls** | Incremental Gmail OAuth scopes (`gmail.readonly` + separate `gmail.send`) and Gemini diagnostics | `docs/screenshots/settings.png` *(add image)* |

---

## REST API Overview

| Domain | Key Endpoints |
|---|---|
| **Health** | `GET /api/health` |
| **Auth & Settings** | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PUT /api/auth/settings` |
| **Profile** | `GET /api/profile`, `PUT /api/profile`, `POST /api/profile/resume` |
| **Email Accounts** | `GET /api/accounts`, `GET /api/accounts/capabilities`, `GET /api/accounts/gmail/auth-url`, `GET /api/accounts/gmail/callback`, `DELETE /api/accounts/{id}`, `POST /api/accounts/mock/connect` |
| **Discovery & Outreach** | `POST /api/outreach/discover`, `POST /api/outreach/companies/inspect-website`, `GET /api/outreach/companies`, `POST /api/outreach/contacts/import`, `POST /api/outreach/contacts/{id}/verify`, `POST /api/outreach/generate`, `PUT /api/outreach/emails/{id}`, `POST /api/outreach/approve`, `POST /api/outreach/send`, `POST /api/outreach/opt-out` |
| **Smart Inbox** | `GET /api/inbox`, `GET /api/inbox/{id}`, `GET /api/inbox/threads/{thread_id}`, `PATCH /api/inbox/{id}`, `POST /api/inbox/sync`, `POST /api/inbox/classify` |
| **AI Replies** | `GET /api/replies/drafts`, `POST /api/replies/generate`, `POST /api/replies/improve`, `PUT /api/replies/drafts/{id}`, `POST /api/replies/approve`, `POST /api/replies/send` |
| **Follow-ups** | `GET /api/followups`, `POST /api/followups`, `PUT /api/followups/{id}`, `POST /api/followups/{id}/suggest`, `POST /api/followups/{id}/cancel`, `POST /api/followups/{id}/send`, `POST /api/followups/check-replies` |
| **Dashboard & Agent** | `GET /api/dashboard/stats`, `GET /api/dashboard/analytics`, `GET /api/dashboard/audit-logs`, `GET /api/agent/tools`, `POST /api/agent/run` |

---

## Security & Privacy Architecture

- **Least-Privilege Gmail OAuth 2.0**: Requests `gmail.readonly` and `userinfo.email` by default; `gmail.send` is requested incrementally only when the user explicitly opts in to sending. Never requests or stores Gmail passwords.
- **Encrypted Token Storage**: OAuth access and refresh tokens are encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`) and strictly omitted from all REST responses, audit logs, and frontend storage.
- **Automatic Log Redaction**: Custom `SensitiveDataLogFilter` attached to Uvicorn, HTTPX, and application loggers strips OAuth `code`, `state`, `access_token`, `refresh_token`, and `Bearer` headers before log emission; SQLAlchemy error handlers never log raw SQL parameters.
- **Prompt-Injection & XSS Defense**: Untrusted email subjects and bodies are wrapped in `<untrusted_*>` boundaries before Gemini prompts, scanned for phishing/injection cues, stripped of scripts and unsafe attributes, and rendered safely in `SafeEmailViewer`.
- **Mandatory Human Approval Boundary**: Outbound outreach, replies, and follow-ups return `403 Forbidden` unless explicitly approved; any draft edit revokes prior approval automatically.
- **SSRF & Rate-Limit Protection**: Website contact inspection rejects localhost, loopback, link-local, and private network ranges; API endpoints enforce sliding-window rate limiting and strict `user_id` tenant scoping.
- **Password & Session Hardening**: Salted `scrypt` (`n=16384, r=8, p=1`) password hashing and signed HS256 JWTs with logout revocation (`jti`).

Further details are documented in [`docs/architecture/security-and-privacy.md`](docs/architecture/security-and-privacy.md) and [`docs/architecture/database-schema.md`](docs/architecture/database-schema.md).

---

## Testing & Quality Verification

All automated tests run against **isolated in-memory or temporary SQLite databases** and mocked external providers—no live emails are sent and no personal database is touched.

```bash
# Backend test suite (25 tests: auth, OAuth, Gemini error handling, SSRF, prompt injection, SQLite WAL & concurrency)
cd backend
pytest -v

# Frontend unit & UI tests (4 tests) + TypeScript production build
cd frontend
npm run test
npm run build
```

---

## Known Limitations & Roadmap

- **Single-Process Local Concurrency**: Per-account sync and token-refresh locks currently use in-process `threading.Lock` primitives designed for single-worker local Uvicorn + SQLite WAL. Multi-worker production deployments on PostgreSQL should replace these with PostgreSQL advisory locks or Redis distributed locks.
- **Local Background Scheduler**: Follow-up checks run in an in-process asyncio scheduler (`LocalBackgroundScheduler`). High-scale production deployments should move periodic jobs to a dedicated task queue (e.g., Celery, Dramatiq, or RQ).
- **Google OAuth App Verification**: In Google Cloud **Testing** mode, Gmail OAuth works free of charge for up to 100 explicitly listed Test Users. Opening the app to unrestricted public Gmail users requires Google's restricted-scope OAuth security verification.
- **Microsoft Graph Integration**: Provider interfaces and environment variables (`MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT_ID`) are architected and ready for future Outlook/Microsoft 365 OAuth wiring.
- **Production Database Migration**: While SQLAlchemy 2.0 models are PostgreSQL-compatible, production deployments should introduce Alembic migrations for zero-downtime schema changes.
