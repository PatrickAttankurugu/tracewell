from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.sar_report import SARReport
from backend.models.audit_log import AuditLog
from backend.schemas.sar import SARResponse, SARUpdate

router = APIRouter(prefix="/api/v1/sar", tags=["SAR"])


@router.get("/", response_model=list[SARResponse])
async def list_sars(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(SARReport)
    if status:
        query = query.where(SARReport.status == status)
    query = query.order_by(SARReport.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{sar_id}", response_model=SARResponse)
async def get_sar(sar_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SARReport).where(SARReport.id == sar_id))
    sar = result.scalar_one_or_none()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR report not found")
    return sar


@router.put("/{sar_id}", response_model=SARResponse)
async def update_sar(
    sar_id: UUID, update: SARUpdate, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(SARReport).where(SARReport.id == sar_id))
    sar = result.scalar_one_or_none()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR report not found")

    update_data = update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if value is not None:
            setattr(sar, field, value.value if hasattr(value, "value") else value)

    await db.commit()
    await db.refresh(sar)
    return sar


@router.post("/{sar_id}/submit")
async def submit_sar(
    sar_id: UUID,
    reviewed_by: str = "analyst",
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(SARReport).where(SARReport.id == sar_id))
    sar = result.scalar_one_or_none()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR report not found")

    from datetime import datetime, timezone

    sar.status = "submitted"
    sar.reviewed_by = reviewed_by
    sar.submitted_at = datetime.now(timezone.utc)

    audit = AuditLog(
        investigation_id=sar.investigation_id,
        agent="human",
        action="sar_submitted",
        details={"sar_id": str(sar_id), "reviewed_by": reviewed_by},
    )
    db.add(audit)
    await db.commit()

    return {"status": "submitted", "sar_id": str(sar_id)}
