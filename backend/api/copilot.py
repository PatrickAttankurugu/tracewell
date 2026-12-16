from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.services.copilot import run_copilot
from backend.services.rate_limit import llm_rate_limit

router = APIRouter(prefix="/api/v1/copilot", tags=["Copilot"])


class ChatTurn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatTurn] = []


@router.post("/chat", dependencies=[Depends(llm_rate_limit)])
async def chat(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    """Ask the Tracewell Copilot a compliance question (agentic tool-calling)."""
    return await run_copilot(
        db, req.message, [{"role": t.role, "content": t.content} for t in req.history]
    )
