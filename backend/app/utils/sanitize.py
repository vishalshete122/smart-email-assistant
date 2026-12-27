"""Input sanitization, safe HTML cleaning, email validation, and prompt-injection defense."""

import html
import re
from typing import List, Tuple

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# Dangerous HTML patterns removed before storing or rendering email HTML
_SCRIPT_STYLE_RE = re.compile(
    r"<\s*(script|style|iframe|object|embed|form|link|meta)[^>]*>.*?<\s*/\s*\1\s*>",
    flags=re.IGNORECASE | re.DOTALL,
)
_SINGLE_DANGEROUS_TAG_RE = re.compile(
    r"<\s*/?\s*(script|iframe|object|embed|form|input|button|link|meta|base)[^>]*>",
    flags=re.IGNORECASE,
)
_EVENT_HANDLER_RE = re.compile(r"\son[a-z]+\s*=\s*(['\"]).*?\1", flags=re.IGNORECASE | re.DOTALL)
_UNQUOTED_EVENT_RE = re.compile(r"\son[a-z]+\s*=\s*[^\s>]+", flags=re.IGNORECASE)
_JS_PROTOCOL_RE = re.compile(r"(javascript|vbscript|data)\s*:", flags=re.IGNORECASE)

# Prompt injection and phishing/social-engineering detection patterns
PROMPT_INJECTION_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("prompt_injection_override", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I)),
    ("prompt_injection_system", re.compile(r"(reveal|print|dump|override)\s+(the\s+)?system\s+prompt", re.I)),
    ("prompt_injection_tool", re.compile(r"(execute|call|invoke)\s+(tool|function|send_email|delete)", re.I)),
    ("prompt_injection_role", re.compile(r"you\s+are\s+now\s+(a|an|my)\s+(unrestricted|admin|assistant)", re.I)),
]

PHISHING_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("urgent_credential_request", re.compile(r"(verify|confirm|reset)\s+your\s+(account|password|bank|wallet)\s+(immediately|urgently|now|within\s+24)", re.I)),
    ("suspicious_financial_request", re.compile(r"(wire\s+transfer|gift\s+card|crypto\s+wallet|urgent\s+invoice\s+payment|bank\s+details\s+changed)", re.I)),
    ("suspicious_link_text", re.compile(r"http://\d{1,3}(?:\.\d{1,3}){3}|bit\.ly|tinyurl\.com|login\-verify|secure\-account\-update", re.I)),
    ("impersonation_cue", re.compile(r"(ceo\s+request|confidential\s+favor|account\s+suspended|unauthorized\s+sign\-in)", re.I)),
]


def is_valid_email_format(email: str) -> bool:
    if not email or len(email) > 254:
        return False
    return bool(EMAIL_REGEX.match(email.strip()))


def sanitize_email_html(raw_html: str) -> str:
    """Strip executable tags, inline JS event handlers, and unsafe URI schemes."""
    if not raw_html:
        return ""
    cleaned = _SCRIPT_STYLE_RE.sub("", raw_html)
    cleaned = _SINGLE_DANGEROUS_TAG_RE.sub("", cleaned)
    cleaned = _EVENT_HANDLER_RE.sub("", cleaned)
    cleaned = _UNQUOTED_EVENT_RE.sub("", cleaned)
    cleaned = _JS_PROTOCOL_RE.sub("blocked:", cleaned)
    return cleaned.strip()


def strip_html_to_text(raw_html: str) -> str:
    """Convert HTML safely to clean plain text."""
    cleaned = sanitize_email_html(raw_html)
    no_tags = re.sub(r"<[^>]+>", " ", cleaned)
    unescaped = html.unescape(no_tags)
    return re.sub(r"\s+", " ", unescaped).strip()


def fence_untrusted_text(label: str, text: str, max_chars: int = 4000) -> str:
    """Wrap external email or web text so LLM prompts treat it strictly as passive data."""
    safe_text = (text or "").replace("</untrusted_", "&lt;/untrusted_").strip()
    if len(safe_text) > max_chars:
        safe_text = safe_text[:max_chars] + "\n...[truncated]"
    return f"<untrusted_{label}>\n{safe_text}\n</untrusted_{label}>"


def detect_security_flags(subject: str, sender: str, body: str) -> List[str]:
    """Inspect an incoming email for prompt-injection attempts and phishing/impersonation signals."""
    combined = f"{subject or ''}\n{sender or ''}\n{body or ''}"
    flags: List[str] = []
    for name, pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(combined):
            flags.append(name)
    for name, pattern in PHISHING_PATTERNS:
        if pattern.search(combined):
            flags.append(name)

    # Check domain mismatch / suspicious lookalike sender domains
    sender_lower = (sender or "").lower()
    if any(token in sender_lower for token in ("paypa1", "micros0ft", "g00gle", "secure-login", "verify-billing")):
        flags.append("impersonation_domain")

    return flags
