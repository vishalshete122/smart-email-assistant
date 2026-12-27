# Database Schema Design

Smart Email Assistant uses SQLAlchemy 2.0 ORM with PostgreSQL-compatible column types and SQLite local support (`PRAGMA foreign_keys=ON`).

## Core Tables

| Table | Purpose | Key Constraints & Indexes |
|---|---|---|
| `users` | Registered accounts & hashed credentials (`scrypt`) | Unique `email` index |
| `user_profiles` | Professional profile, skills, objective, resume metadata | 1:1 unique FK to `users.id` |
| `email_accounts` | Connected Gmail / Microsoft / Mock accounts; Fernet-encrypted tokens | Unique `(user_id, provider, email_address)`; tokens excluded from API schemas |
| `companies` | Discovered organizations with industry, website, source URL | Indexed `(user_id, name)`, `is_sample_data` flag |
| `contacts` | Publicly listed or user-provided contacts linked to companies | FK `company_id`, `verification_status`, `source_url`, `opted_out` |
| `suppressed_recipients` | Opt-out and bounce suppression list per user | Unique `(user_id, email)` |
| `campaigns` | Outreach campaigns grouped by objective and target criteria | FK `user_id` |
| `outreach_emails` | Personalized drafts, approval metadata, delivery history | FK `campaign_id`, `contact_id`, unique duplicate guard check per user/recipient/campaign |
| `email_threads` | Conversation thread grouping across inbox & sent messages | Unique `(email_account_id, provider_thread_id)` |
| `inbox_messages` | Synced messages with AI category, priority, summary, suspicious flags | Unique `(email_account_id, provider_message_id)` prevents duplicate sync |
| `reply_drafts` | Hint-driven AI reply drafts, tone, edit history, approval status | FK `user_id`, optional FK `inbox_message_id` |
| `follow_ups` | Follow-up schedules, intervals, overdue status, reply auto-cancellation | FK `user_id`, optional FK `outreach_email_id`, `status` index |
| `audit_logs` | Security and action trail (auth, approvals, sends, syncs) | Indexed `(user_id, action, created_at)` — never logs secrets or full private bodies |
