"""AI Agent Orchestrator routes exposing tool metadata and intent execution."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgentOrchestrator
from app.agents.tools import get_tool_catalog_metadata
from app.api.deps import get_current_user
from app.database.session import get_db
from app.integrations.ai_provider import get_ai_provider, get_ai_status
from app.models.user import User
from app.schemas.agent import AgentRunRequest, AgentRunResponse

router = APIRouter(prefix="/agent", tags=["AI Agent Orchestrator"])


@router.get("/tools")
def list_agent_tools(_current_user: User = Depends(get_current_user)):
    return {"tools": get_tool_catalog_metadata()}


@router.get("/ai-status")
def read_ai_status(_current_user: User = Depends(get_current_user)):
    return get_ai_status()


@router.post("/verify-ai")
def verify_ai_connection(_current_user: User = Depends(get_current_user)):
    provider = get_ai_provider()
    return provider.verify_connection()


@router.post("/run", response_model=AgentRunResponse)
def run_agent(
    payload: AgentRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orchestrator = AgentOrchestrator(db, current_user)
    return orchestrator.run(intent=payload.intent, context=payload.context)
