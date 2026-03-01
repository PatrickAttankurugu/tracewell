from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.investigation import Investigation
from backend.models.finding import Finding
from backend.models.audit_log import AuditLog
from backend.schemas.investigation import (
    InvestigationResponse,
    InvestigationDetail,
    InvestigationList,
)

router = APIRouter(prefix="/api/v1/investigations", tags=["Investigations"])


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
