"""AI Agent Orchestrator request/response schemas."""

from typing import Any, Dict, List

from pydantic import BaseModel, Field


class AgentRunRequest(BaseModel):
    intent: str = Field(..., min_length=3, max_length=2000)
    context: Dict[str, Any] = Field(default_factory=dict)


class AgentToolCallTrace(BaseModel):
    tool_name: str
    permission_checked: bool
    requires_user_approval: bool
    status: str
    summary: str


class AgentRunResponse(BaseModel):
    selected_tools: List[str]
    provider_used: str
    summary: str
    traces: List[AgentToolCallTrace]
    result: Dict[str, Any]
