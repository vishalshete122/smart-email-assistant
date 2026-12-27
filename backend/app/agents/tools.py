"""Nine structured AI agent tools with clear separation between reasoning, permissions, and execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List


@dataclass
class AgentToolSpec:
    name: str
    description: str
    requires_user_approval: bool
    parameters: Dict[str, Any]
    handler: Callable[..., Dict[str, Any]]


def get_tool_catalog_metadata() -> List[Dict[str, Any]]:
    """Declarative metadata for all 9 Smart Email Assistant tools."""
    return [
        {
            "name": "profile_analyzer",
            "description": "Analyze the user's professional profile, skills, and objective to identify strengths and positioning.",
            "requires_user_approval": False,
            "parameters": {
                "type": "object",
                "properties": {"focus": {"type": "string", "description": "Optional target role or service focus."}},
            },
        },
        {
            "name": "company_discovery",
            "description": "Search authorized public/sample company sources for matching companies and contacts without fabricating emails.",
            "requires_user_approval": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "industry": {"type": "string"},
                    "location": {"type": "string"},
                    "role": {"type": "string"},
                },
            },
        },
        {
            "name": "contact_verification",
            "description": "Check contact email format, suppression status, and source attribution honestly.",
            "requires_user_approval": False,
            "parameters": {
                "type": "object",
                "properties": {"contact_id": {"type": "integer"}},
            },
        },
        {
            "name": "email_personalization",
            "description": "Generate a personalized cold outreach email draft grounded in profile and company context.",
            "requires_user_approval": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "company_name": {"type": "string"},
                    "objective": {"type": "string"},
                },
            },
        },
        {
            "name": "inbox_classifier",
            "description": "Classify synced inbox messages into IMPORTANT, NORMAL, LOW_PRIORITY, or SUSPICIOUS with prompt-injection defense.",
            "requires_user_approval": False,
            "parameters": {"type": "object", "properties": {}},
        },
        {
            "name": "email_summarizer",
            "description": "Summarize an inbox email and extract next-step action items safely.",
            "requires_user_approval": False,
            "parameters": {
                "type": "object",
                "properties": {"inbox_message_id": {"type": "integer"}},
            },
        },
        {
            "name": "reply_generator",
            "description": "Generate an editable reply draft from a short natural-language user hint without inventing commitments.",
            "requires_user_approval": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "inbox_message_id": {"type": "integer"},
                    "user_hint": {"type": "string"},
                    "tone": {"type": "string"},
                },
            },
        },
        {
            "name": "followup_manager",
            "description": "Inspect pending/overdue follow-ups, cancel conversations with replies, and draft polite follow-ups.",
            "requires_user_approval": False,
            "parameters": {"type": "object", "properties": {}},
        },
        {
            "name": "email_sending_service",
            "description": "Dispatch an outbound email ONLY after verifying explicit user approval, daily limits, deduplication, and opt-out suppression.",
            "requires_user_approval": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "resource_type": {"type": "string", "enum": ["outreach", "reply", "followup"]},
                    "resource_id": {"type": "integer"},
                },
            },
        },
    ]
