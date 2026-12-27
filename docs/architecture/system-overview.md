# Smart Email Assistant — System Architecture Overview

## 1. Architectural Principles

Smart Email Assistant is structured as a modular, full-stack web application with strict separation of concerns:

1. **Presentation Layer (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS SPA communicating solely via authenticated JSON REST APIs. Never handles OAuth secrets, database access, or direct LLM keys.
2. **API & Security Boundary (`backend/app/api/`, `backend/app/core/`)**: FastAPI routers enforcing Pydantic schema validation, JWT Bearer authentication, per-user data isolation, sliding-window rate limiting, CORS restrictions, and audit logging.
3. **Agent Orchestration Layer (`backend/app/agents/`)**: Separates AI reasoning from deterministic tool execution and explicit human-in-the-loop permission checks. The AI never executes sensitive outbound email actions without an approved database record created directly by the user.
4. **Domain Services (`backend/app/services/`)**: Business logic for authentication, user profiles, cold outreach, company discovery, smart inbox sync/classification, reply generation, follow-up tracking, analytics, and background scheduling.
5. **External Integrations (`backend/app/integrations/`)**:
   - **LLM Provider Interface**: Pluggable `BaseAIProvider` supporting `GeminiAIProvider` (using `google-genai` Interactions API with structured JSON outputs and tool calling) and `MockAIProvider` (zero-cost deterministic fallback).
   - **Email Provider Interface**: Pluggable `BaseEmailProvider` supporting `GmailEmailProvider` (OAuth 2.0 + Gmail REST API), `MicrosoftGraphProvider` (architecture-ready stub), and `MockEmailProvider` (safe local mailbox simulation).
   - **Discovery Sources**: Authorized public/sample directory adapters and user-imported CSV/JSON lists with explicit source attribution and non-fabricated contact verification states.
6. **Persistence Layer (`backend/app/database/`, `backend/app/models/`)**: SQLAlchemy 2.0 ORM targeting SQLite for local development and PostgreSQL for production deployment.

## 2. Mock Mode vs Live Mode

The application dynamically inspects runtime environment variables and explicitly surfaces its operational mode via `GET /api/health` and UI status badges:

| Subsystem | Live Mode Trigger | Safe Mock Fallback |
|---|---|---|
| AI Engine | `GEMINI_API_KEY` set & `google-genai` installed | `MockAIProvider` (deterministic structured JSON generation & classification) |
| Email Sync & Send | Connected Gmail OAuth 2.0 account | `MockEmailProvider` (local simulated mailbox using RFC 2606 `.example.com` sample data) |
| Company Discovery | Authorized public website metadata + user imports | Curated sample directory flagged with `is_sample_data=true` |
| Database | `DATABASE_URL=postgresql+psycopg://...` | Local SQLite (`smart_email_assistant.db`) |

## 3. Background Task Architecture

A lightweight in-process background scheduler (`scheduler_service.py`) runs periodic maintenance tasks without requiring Redis or Celery for local development:
- **Inbox Sync Check**: Synchronizes connected accounts respecting deduplication rules.
- **Follow-up Monitor**: Evaluates sent emails, detects replies in matching threads, automatically cancels pending follow-ups when replies arrive, and flags overdue follow-ups for user review (never sending automatically without explicit opt-in permission).
