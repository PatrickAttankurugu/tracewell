from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.alert import Alert
from backend.models.customer import Customer
from backend.models.investigation import Investigation, InvestigationStatus
from backend.schemas.alert import AlertCreate, AlertResponse, AlertList

router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts"])


@router.post("/", response_model=AlertResponse, status_code=201)
async def create_alert(alert_in: AlertCreate, db: AsyncSession = Depends(get_db)):
    # Verify customer exists
    result = await db.execute(select(Customer).where(Customer.id == alert_in.customer_id))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    alert = Alert(
        type=alert_in.type.value,
        source=alert_in.source,
        customer_id=alert_in.customer_id,
        raw_data=alert_in.raw_data,
        priority=alert_in.priority.value,
    )
    db.add(alert)
    await db.flush()

    # Auto-create investigation
    investigation = Investigation(
        alert_id=alert.id,
        customer_id=alert_in.customer_id,
        status=InvestigationStatus.pending.value,
    )
    db.add(investigation)
    await db.commit()
    await db.refresh(alert)
    return alert


@router.get("/", response_model=AlertList)
async def list_alerts(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    priority: str | None = None,
    processed: bool | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(Alert)
    count_query = select(func.count(Alert.id))

    if priority:
        query = query.where(Alert.priority == priority)
        count_query = count_query.where(Alert.priority == priority)
    if processed is not None:
        query = query.where(Alert.processed == processed)
        count_query = count_query.where(Alert.processed == processed)

    query = query.order_by(Alert.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(query)
    alerts = result.scalars().all()

    total_result = await db.execute(count_query)
    total = total_result.scalar()

    return AlertList(alerts=alerts, total=total)
