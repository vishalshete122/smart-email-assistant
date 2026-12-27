# Architecture Diagrams

## High-Level System Architecture

```mermaid
flowchart LR
    U["User Browser (React + Vite + Tailwind)"] -->|HTTPS / JWT REST| API["FastAPI Backend"]
    API --> AUTH["Auth & Security Layer (JWT, scrypt, Rate Limit, Audit)"]
    API --> ORCH["AI Agent Orchestrator & 9 Tools"]
    API --> SVC["Domain Services (Outreach, Inbox, Reply, Follow-up)"]
    ORCH --> AI["LLM Provider Interface"]
    AI -->|API Key Set| GEM["Google Gemini API (google-genai)"]
    AI -->|Local / Free| MOCKAI["Mock AI Provider"]
    SVC --> EMAIL["Email Provider Interface"]
    EMAIL -->|OAuth 2.0| GMAIL["Gmail API"]
    EMAIL -->|Future Ready| MSGRAPH["Microsoft Graph API"]
    EMAIL -->|Local Testing| MOCKMAIL["Mock Email Provider"]
    SVC --> DB["SQLAlchemy ORM (SQLite / PostgreSQL)"]
    SCHED["Background Scheduler"] --> SVC
```

## Approval-Gated Email Sending Flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend
    participant Agent as AI Agent
    participant Provider as Email Provider

    User->>Frontend: Request draft (Outreach / Reply / Follow-up)
    Frontend->>Backend: POST /api/.../generate
    Backend->>Agent: Generate structured draft (untrusted data fenced)
    Agent-->>Backend: Draft JSON (subject, body, rationale)
    Backend-->>Frontend: Draft stored with status=draft
    User->>Frontend: Review, edit & click Approve
    Frontend->>Backend: POST /api/.../approve
    Backend-->>Frontend: Draft status=approved, approved_at recorded
    User->>Frontend: Click Send (confirmation dialog)
    Frontend->>Backend: POST /api/.../send
    Backend->>Backend: Verify approval, daily limit, dedup & suppression
    Backend->>Provider: Dispatch message (Gmail or Mock)
    Provider-->>Backend: Delivery receipt / provider message ID
    Backend-->>Frontend: Status=sent + audit log + follow-up tracker
```
