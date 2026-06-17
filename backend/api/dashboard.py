from fastapi import APIRouter, Depends
from sqlalchemy import select, func, case, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.alert import Alert
from backend.models.investigation import Investigation
from backend.models.sar_report import SARReport
from backend.models.audit_log import AuditLog
from backend.models.transaction import Transaction
from backend.models.customer import Customer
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


@router.get("/risk-distribution")
async def get_risk_distribution(db: AsyncSession = Depends(get_db)):
    """Get distribution of investigations by risk level."""
    result = await db.execute(
        select(
            Investigation.risk_level,
            func.count(Investigation.id),
        )
        .where(Investigation.risk_level.isnot(None))
        .group_by(Investigation.risk_level)
    )
    rows = result.all()
    distribution = {row[0]: row[1] for row in rows}
    return {
        "low": distribution.get("low", 0),
        "medium": distribution.get("medium", 0),
        "high": distribution.get("high", 0),
        "critical": distribution.get("critical", 0),
    }


@router.get("/typology-summary")
async def get_typology_summary(db: AsyncSession = Depends(get_db)):
    """Get summary of detected typologies across all investigations."""
    result = await db.execute(
        select(Investigation.findings_summary)
        .where(Investigation.findings_summary.isnot(None))
    )
    investigations = result.scalars().all()

    typology_counts = {}
    for summary in investigations:
        if isinstance(summary, dict):
            for typology in summary.get("typologies_detected", []):
                if typology:
                    typology_counts[typology] = typology_counts.get(typology, 0) + 1

    return {
        "typologies": [
            {"name": name, "count": count}
            for name, count in sorted(typology_counts.items(), key=lambda x: -x[1])
        ],
        "total_detected": sum(typology_counts.values()),
    }


@router.get("/timeseries")
async def get_timeseries(days: int = 30, db: AsyncSession = Depends(get_db)):
    """Daily counts of alerts created and investigations completed over a window.
    Powers the dashboard trend chart."""
    from datetime import datetime, timezone, timedelta

    since = datetime.now(timezone.utc) - timedelta(days=days)

    alert_rows = (await db.execute(
        select(func.date(Alert.created_at), func.count(Alert.id))
        .where(Alert.created_at >= since)
        .group_by(func.date(Alert.created_at))
    )).all()
    inv_rows = (await db.execute(
        select(func.date(Investigation.created_at), func.count(Investigation.id))
        .where(Investigation.created_at >= since)
        .group_by(func.date(Investigation.created_at))
    )).all()

    alerts_by_day = {str(r[0]): r[1] for r in alert_rows}
    invs_by_day = {str(r[0]): r[1] for r in inv_rows}

    # Build a continuous daily series (zero-filled) so the chart has no gaps.
    series = []
    start = (datetime.now(timezone.utc) - timedelta(days=days - 1)).date()
    for i in range(days):
        d = str(start + timedelta(days=i))
        series.append({
            "date": d,
            "alerts": alerts_by_day.get(d, 0),
            "investigations": invs_by_day.get(d, 0),
        })
    return {"series": series, "days": days}


@router.get("/sar-pipeline")
async def get_sar_pipeline(db: AsyncSession = Depends(get_db)):
    """SAR counts by lifecycle stage (draft -> review -> approved -> submitted -> filed)."""
    rows = (await db.execute(
        select(SARReport.status, func.count(SARReport.id)).group_by(SARReport.status)
    )).all()
    counts = {r[0]: r[1] for r in rows}
    stages = ["draft", "under_review", "approved", "submitted", "filed", "rejected"]
    return {
        "pipeline": [{"stage": s, "count": counts.get(s, 0)} for s in stages],
        "total": sum(counts.values()),
    }


@router.get("/volume-stats")
async def get_volume_stats(db: AsyncSession = Depends(get_db)):
    """Get transaction volume statistics."""
    total_txns = (await db.execute(select(func.count(Transaction.id)))).scalar() or 0
    total_volume = (await db.execute(select(func.sum(Transaction.amount)))).scalar() or 0
    total_customers = (await db.execute(select(func.count(Customer.id)))).scalar() or 0

    # Flagged transactions
    flagged = (await db.execute(
        select(func.count(Transaction.id)).where(Transaction.risk_flags.isnot(None))
    )).scalar() or 0

    return {
        "total_transactions": total_txns,
        "total_volume": round(total_volume, 2),
        "total_customers": total_customers,
        "flagged_transactions": flagged,
        "flagged_percentage": round(flagged / max(total_txns, 1) * 100, 1),
    }
