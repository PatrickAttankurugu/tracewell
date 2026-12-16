from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db, async_session
from backend.models.investigation import Investigation
from backend.models.finding import Finding
from backend.models.audit_log import AuditLog
from backend.schemas.investigation import (
    InvestigationResponse,
    InvestigationDetail,
    InvestigationList,
)
from backend.services.rate_limit import llm_rate_limit

router = APIRouter(prefix="/api/v1/investigations", tags=["Investigations"])


class AssignRequest(BaseModel):
    analyst_id: UUID | None = None
    analyst_name: str


@router.get("/", response_model=InvestigationList)
async def list_investigations(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: str | None = None,
    risk_level: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Investigation)
    count_query = select(func.count(Investigation.id))

    if status:
        query = query.where(Investigation.status == status)
        count_query = count_query.where(Investigation.status == status)
    if risk_level:
        query = query.where(Investigation.risk_level == risk_level)
        count_query = count_query.where(Investigation.risk_level == risk_level)

    query = query.order_by(Investigation.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(query)
    investigations = result.scalars().all()

    total_result = await db.execute(count_query)
    total = total_result.scalar()

    return InvestigationList(investigations=investigations, total=total)


@router.get("/{investigation_id}", response_model=InvestigationDetail)
async def get_investigation(investigation_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )
    investigation = result.scalar_one_or_none()
    if not investigation:
        raise HTTPException(status_code=404, detail="Investigation not found")

    findings_result = await db.execute(
        select(Finding)
        .where(Finding.investigation_id == investigation_id)
        .order_by(Finding.created_at)
    )
    findings = findings_result.scalars().all()

    return InvestigationDetail(
        **{c.name: getattr(investigation, c.name) for c in investigation.__table__.columns},
        findings=findings,
    )


@router.post("/{investigation_id}/approve")
async def approve_investigation(
    investigation_id: UUID,
    reviewed_by: str = "analyst",
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )
    investigation = result.scalar_one_or_none()
    if not investigation:
        raise HTTPException(status_code=404, detail="Investigation not found")

    investigation.status = "completed"
    from datetime import datetime, timezone
    investigation.completed_at = datetime.now(timezone.utc)

    audit = AuditLog(
        investigation_id=investigation_id,
        agent="human",
        action="investigation_approved",
        details={"reviewed_by": reviewed_by},
    )
    db.add(audit)
    await db.commit()

    return {"status": "approved", "investigation_id": str(investigation_id)}


@router.post("/{investigation_id}/assign", response_model=InvestigationResponse)
async def assign_investigation(
    investigation_id: UUID, body: AssignRequest, db: AsyncSession = Depends(get_db)
):
    """Assign an investigation to an analyst (case ownership)."""
    inv = (await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")
    inv.assigned_analyst_id = body.analyst_id
    inv.assigned_analyst_name = body.analyst_name
    db.add(AuditLog(
        investigation_id=investigation_id, agent="human",
        action="investigation_assigned", details={"analyst": body.analyst_name},
    ))
    await db.commit()
    await db.refresh(inv)
    return inv


async def _rerun(investigation_id: UUID):
    """Background re-run of the agent workflow for an existing investigation."""
    from backend.services.investigation_runner import run_investigation
    async with async_session() as db:
        await run_investigation(investigation_id, db)


@router.post("/{investigation_id}/run", dependencies=[Depends(llm_rate_limit)])
async def run_investigation_endpoint(
    investigation_id: UUID, background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Re-run the multi-agent workflow for an investigation. Progress streams over
    the WebSocket at /ws/investigations/{id}: used by the live investigation theater."""
    inv = (await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")
    inv.status = "in_progress"
    await db.commit()
    background_tasks.add_task(_rerun, investigation_id)
    return {"status": "running", "investigation_id": str(investigation_id)}


@router.get("/{investigation_id}/similar")
async def similar_cases(investigation_id: UUID, db: AsyncSession = Depends(get_db)):
    """Find investigations semantically similar to this one (precedent matching)."""
    from backend.services.similarity import find_similar_cases
    return await find_similar_cases(db, str(investigation_id))


@router.get("/{investigation_id}/timeline")
async def get_timeline(investigation_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AuditLog)
        .where(AuditLog.investigation_id == investigation_id)
        .order_by(AuditLog.timestamp)
    )
    logs = result.scalars().all()
    return [
        {
            "id": str(log.id),
            "agent": log.agent,
            "action": log.action,
            "details": log.details,
            "timestamp": log.timestamp.isoformat(),
        }
        for log in logs
    ]
