from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.alert import Alert
from backend.models.investigation import Investigation
from backend.models.sar_report import SARReport
from backend.models.audit_log import AuditLog
from backend.schemas.dashboard import DashboardStats

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
async def get_stats(db: AsyncSession = Depends(get_db)):
    total_alerts = (await db.execute(select(func.count(Alert.id)))).scalar() or 0
    pending = (
        await db.execute(
            select(func.count(Investigation.id)).where(
                Investigation.status.in_(["pending", "in_progress"])
            )
        )
    ).scalar() or 0
    completed = (
        await db.execute(
            select(func.count(Investigation.id)).where(
                Investigation.status == "completed"
            )
        )
    ).scalar() or 0
    escalated = (
        await db.execute(
            select(func.count(Investigation.id)).where(
                Investigation.status == "escalated"
            )
        )
    ).scalar() or 0
    sar_count = (await db.execute(select(func.count(SARReport.id)))).scalar() or 0
    avg_risk = (
        await db.execute(
            select(func.avg(Investigation.risk_score)).where(
                Investigation.risk_score.isnot(None)
            )
        )
    ).scalar()

    return DashboardStats(
        total_alerts=total_alerts,
        pending_investigations=pending,
        completed_investigations=completed,
        escalated_cases=escalated,
        sar_reports_filed=sar_count,
        average_risk_score=round(avg_risk, 2) if avg_risk else None,
    )


@router.get("/recent")
async def get_recent_activity(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(20)
    )
    logs = result.scalars().all()
    return [
        {
            "id": str(log.id),
            "action": log.action,
            "agent": log.agent,
            "details": log.details,
            "timestamp": log.timestamp.isoformat(),
        }
        for log in logs
    ]
