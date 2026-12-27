# Security & Privacy Architecture

## Implemented Controls

1. **Password Security**: Passwords are salted with 16 bytes of cryptographic randomness and hashed with `hashlib.scrypt` (`n=16384, r=8, p=1`), verified using constant-time `hmac.compare_digest`.
2. **Authentication & Isolation**: Short-lived signed JWT Bearer tokens (`HS256`) identify the authenticated user. Every database query filters strictly by `user_id == current_user.id` to enforce tenant isolation.
3. **OAuth Token Protection**: Access and refresh tokens are encrypted at rest with Fernet (AES-128-CBC + HMAC-SHA256) derived from `TOKEN_ENCRYPTION_KEY`/`SECRET_KEY` and are never returned in API responses or written to logs.
4. **Minimum Gmail Scopes**: OAuth requests default to `gmail.readonly` for Smart Inbox sync and request `gmail.send` only when the user enables sending capabilities.
5. **Approval Enforcement**: Outbound emails (cold outreach, replies, follow-ups) cannot be sent unless explicitly marked `approved` by the authenticated user via a dedicated approval endpoint. The AI agent cannot bypass this check.
6. **Anti-Spam & Suppression Guardrails**:
   - Daily outreach sending cap (`DAILY_OUTREACH_SEND_LIMIT`, default 25/day).
   - Duplicate prevention blocking repeated sends to the same recipient in the same campaign or within 24 hours.
   - Opt-out and bounce suppression registry automatically blocking outreach and follow-ups.
7. **Prompt Injection Defense**:
   - Incoming email subjects, senders, and bodies are fenced in `<untrusted_email_content>` blocks with strict system prompts instructing the model to treat them purely as passive data.
   - Heuristic detector inspects incoming content for prompt-injection directives, credential phishing, suspicious links, and impersonation cues, flagging messages as `SUSPICIOUS`.
8. **Safe Email Rendering**: Incoming HTML bodies are sanitized server-side (stripping `<script>`, `<iframe>`, event handlers, `javascript:` URIs) and rendered safely on the frontend without unsanitized `dangerouslySetInnerHTML`.
9. **Rate Limiting & CORS**: Sliding-window rate limiter protects API endpoints; CORS restricts origins to configured frontend URLs.
10. **Audit Logging**: Critical actions (register, login, account connect/disconnect, approve, send, opt-out) are logged to `audit_logs` without storing passwords, tokens, or raw email contents.
