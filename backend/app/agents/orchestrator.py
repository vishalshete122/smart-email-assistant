"""AI Agent Orchestrator separating reasoning, permission checks, and tool execution."""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.agents.tools import get_tool_catalog_metadata
from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.integrations.ai_provider import get_ai_provider
from app.integrations.discovery_sources import (
    discover_public_companies,
    evaluate_contact_verification,
    search_sample_directory,
)
from app.models.company import Contact
from app.models.followup import FollowUp
from app.models.inbox import InboxMessage
from app.models.user import User, UserProfile
from app.schemas.agent import AgentRunResponse, AgentToolCallTrace


class AgentOrchestrator:
    """Routes natural-language user intents across the 9 modular tools with strict permission gates."""

    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        self.ai = get_ai_provider()

    def run(self, *, intent: str, context: Dict[str, Any]) -> AgentRunResponse:
        catalog = get_tool_catalog_metadata()
        selection = self.ai.select_agent_tools(intent=intent, tool_declarations=catalog)

        traces: List[AgentToolCallTrace] = []
        results: Dict[str, Any] = {}

        for tool_name in selection.selected_tools:
            spec = next((item for item in catalog if item["name"] == tool_name), None)
            if not spec:
                continue

            # Explicit security boundary: AI reasoning can NEVER auto-send unapproved emails
            if spec["requires_user_approval"]:
                traces.append(
                    AgentToolCallTrace(
                        tool_name=tool_name,
                        permission_checked=True,
                        requires_user_approval=True,
                        status="blocked_requires_explicit_approval",
                        summary=(
                            "Blocked automatic execution: outbound email sending requires explicit human approval "
                            "via the dedicated Approve & Send confirmation flow."
                        ),
                    )
                )
                results[tool_name] = {
                    "allowed": False,
                    "reason": "Explicit user approval required before sending any email.",
                }
                continue

            tool_output, summary = self._execute_safe_tool(tool_name, intent=intent, context=context)
            traces.append(
                AgentToolCallTrace(
                    tool_name=tool_name,
                    permission_checked=True,
                    requires_user_approval=False,
                    status="completed",
                    summary=summary,
                )
            )
            results[tool_name] = tool_output

        log_audit_event(
            self.db,
            user_id=self.user.id,
            action="agent.orchestrate",
            resource_type="agent",
            status="success",
            details={"selected_tools": selection.selected_tools, "provider": self.ai.provider_name},
        )

        return AgentRunResponse(
            selected_tools=selection.selected_tools,
            provider_used=self.ai.provider_name,
            summary=selection.reasoning,
            traces=traces,
            result=results,
        )

    def _execute_safe_tool(
        self,
        tool_name: str,
        *,
        intent: str,
        context: Dict[str, Any],
    ) -> tuple[Dict[str, Any], str]:
        if tool_name == "profile_analyzer":
            profile = self.db.query(UserProfile).filter(UserProfile.user_id == self.user.id).first()
            profile_dict = {
                "full_name": self.user.full_name,
                "headline": profile.headline if profile else "",
                "skills": profile.skills if profile else [],
                "experience": profile.experience if profile else "",
                "professional_domain": profile.professional_domain if profile else "",
                "target_job_roles": profile.target_job_roles if profile else [],
                "freelance_services": profile.freelance_services if profile else [],
                "objective": profile.objective if profile else "find_job",
                "portfolio_url": profile.portfolio_url if profile else "",
                "linkedin_url": profile.linkedin_url if profile else "",
            }
            analysis = self.ai.analyze_profile(profile_dict)
            return analysis.model_dump(), f"Analyzed profile ({len(analysis.strengths)} strengths identified)."

        if tool_name == "company_discovery":
            settings = get_settings()
            profile = self.db.query(UserProfile).filter(UserProfile.user_id == self.user.id).first()
            if settings.effective_allow_mock_mode and context.get("use_sample_directory"):
                leads = search_sample_directory(
                    industry=str(context.get("industry", "")),
                    location=str(context.get("location", "")),
                    role=str(context.get("role", "")),
                    objective=str(context.get("objective", "")),
                )
            else:
                leads, _warnings = discover_public_companies(
                    industry=str(context.get("industry", "")),
                    location=str(context.get("location", "")),
                    role=str(context.get("role", "")),
                    objective=str(context.get("objective", "")),
                    profile_skills=list(profile.skills or []) if profile else [],
                    profile_roles=list(profile.target_job_roles or []) if profile else [],
                    profile_domain=profile.professional_domain if profile else "",
                    limit=5,
                )
            payload = [
                {
                    "company_name": l.company_name,
                    "industry": l.industry,
                    "location": l.location,
                    "website": l.website,
                    "source_name": l.source_name,
                    "source_url": l.source_url,
                    "contact_name": l.contact_name,
                    "email": l.email,
                    "verification_status": l.verification_status,
                    "is_sample_data": l.is_sample_data,
                }
                for l in leads[:5]
            ]
            return {"companies": payload}, f"Discovered {len(payload)} company record(s) from public sources."

        if tool_name == "contact_verification":
            contact_id = context.get("contact_id")
            if contact_id:
                contact = (
                    self.db.query(Contact)
                    .filter(Contact.id == int(contact_id), Contact.user_id == self.user.id)
                    .first()
                )
                if contact:
                    status, notes = evaluate_contact_verification(
                        email=contact.email,
                        source_type=contact.source_type,
                        opted_out=contact.opted_out,
                    )
                    return {"contact_id": contact.id, "verification_status": status, "notes": notes}, notes
            return {"verification_status": "no_contact_selected"}, "Provide a contact_id to verify."

        if tool_name == "email_personalization":
            profile = self.db.query(UserProfile).filter(UserProfile.user_id == self.user.id).first()
            draft = self.ai.generate_cold_email(
                profile_data={
                    "full_name": self.user.full_name,
                    "headline": profile.headline if profile else "",
                    "skills": profile.skills if profile else [],
                    "experience": profile.experience if profile else "",
                    "portfolio_url": profile.portfolio_url if profile else "",
                    "linkedin_url": profile.linkedin_url if profile else "",
                },
                objective=str(context.get("objective", "job_opportunity")),
                company_data={
                    "name": str(context.get("company_name", "Target Company")),
                    "industry": str(context.get("industry", "Technology")),
                    "opportunity_context": str(context.get("opportunity_context", "")),
                },
                contact_data={
                    "full_name": str(context.get("recipient_name", "")),
                    "role": str(context.get("recipient_role", "Hiring Team")),
                },
                tone=str(context.get("tone", "professional")),
            )
            return draft.model_dump(), f"Drafted personalized outreach subject: '{draft.subject}'."

        if tool_name == "inbox_classifier":
            messages = (
                self.db.query(InboxMessage)
                .filter(InboxMessage.user_id == self.user.id, InboxMessage.is_archived.is_(False))
                .order_by(InboxMessage.received_at.desc())
                .limit(10)
                .all()
            )
            counts: Dict[str, int] = {"IMPORTANT": 0, "NORMAL": 0, "LOW_PRIORITY": 0, "SUSPICIOUS": 0}
            for msg in messages:
                counts[msg.category] = counts.get(msg.category, 0) + 1
            return {"total_inspected": len(messages), "categories": counts}, (
                f"Inspected {len(messages)} inbox messages ({counts['IMPORTANT']} important, "
                f"{counts['SUSPICIOUS']} suspicious)."
            )

        if tool_name == "email_summarizer":
            msg_id = context.get("inbox_message_id")
            msg = (
                self.db.query(InboxMessage)
                .filter(InboxMessage.id == int(msg_id), InboxMessage.user_id == self.user.id)
                .first()
                if msg_id
                else self.db.query(InboxMessage)
                .filter(InboxMessage.user_id == self.user.id)
                .order_by(InboxMessage.received_at.desc())
                .first()
            )
            if not msg:
                return {"summary": "No inbox messages available to summarize yet."}, "No messages found."
            summary = self.ai.summarize_email(
                subject=msg.subject,
                sender=msg.sender_email,
                body_text=msg.body_text,
            )
            return summary.model_dump(), f"Summarized '{msg.subject}' (urgency: {summary.urgency})."

        if tool_name == "reply_generator":
            hint = str(context.get("user_hint") or intent)
            draft = self.ai.generate_reply(
                user_name=self.user.full_name,
                original_subject=str(context.get("original_subject", "Project Update")),
                original_body=str(context.get("original_body", "")),
                user_hint=hint,
                tone=str(context.get("tone", "professional")),
            )
            return draft.model_dump(), f"Generated editable reply draft in '{draft.tone_applied}' tone."

        if tool_name == "followup_manager":
            pending = (
                self.db.query(FollowUp)
                .filter(FollowUp.user_id == self.user.id, FollowUp.status.in_(["pending", "overdue"]))
                .all()
            )
            return {
                "pending_count": len(pending),
                "items": [
                    {
                        "id": f.id,
                        "recipient_email": f.recipient_email,
                        "subject": f.original_subject,
                        "status": f.status,
                    }
                    for f in pending[:10]
                ],
            }, f"Found {len(pending)} pending/overdue follow-up(s)."

        return {}, f"Tool '{tool_name}' completed."
