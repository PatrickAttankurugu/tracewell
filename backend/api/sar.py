from datetime import datetime, timezone, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.database import get_db
from backend.models.sar_report import SARReport, SARStatus
from backend.models.investigation import Investigation
from backend.models.customer import Customer
from backend.models.alert import Alert
from backend.models.finding import Finding
from backend.models.audit_log import AuditLog
from backend.schemas.sar import SARResponse, SARUpdate
from backend.services.rate_limit import llm_rate_limit

router = APIRouter(prefix="/api/v1/sar", tags=["SAR"])


def _reference_number(db_count: int) -> str:
    """Generate an NFIU-style SAR reference, e.g. SAR-2026-000042."""
    year = datetime.now(timezone.utc).year
    return f"SAR-{year}-{db_count + 1:06d}"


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


@router.post("/generate/{investigation_id}", response_model=SARResponse,
             dependencies=[Depends(llm_rate_limit)])
async def generate_sar(investigation_id: UUID, db: AsyncSession = Depends(get_db)):
    """Draft a SAR from a completed investigation's findings using the SAR agent.

    Idempotent-ish: if a SAR already exists for the investigation, it is returned
    rather than duplicated."""
    inv = (await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    existing = (await db.execute(
        select(SARReport).where(SARReport.investigation_id == investigation_id)
    )).scalar_one_or_none()
    if existing:
        return existing

    customer = (await db.execute(
        select(Customer).where(Customer.id == inv.customer_id)
    )).scalar_one_or_none()
    alert = (await db.execute(
        select(Alert).where(Alert.id == inv.alert_id)
    )).scalar_one_or_none()
    findings_rows = (await db.execute(
        select(Finding).where(Finding.investigation_id == investigation_id)
    )).scalars().all()
    findings_by_agent = {f.agent_type: f.evidence for f in findings_rows}

    customer_data = {
        "id": str(customer.id) if customer else "",
        "name": customer.name if customer else "Unknown",
        "customer_type": customer.customer_type if customer else "individual",
        "jurisdiction": customer.jurisdiction if customer else "NG",
    } if customer else {}
    alert_data = {
        "type": alert.type if alert else "unknown",
        "priority": alert.priority if alert else "medium",
        "raw_data": alert.raw_data if alert else {},
    } if alert else {}

    from backend.agents.sar import SARAgent
    agent = SARAgent()
    sar_draft = await agent.generate(
        investigation_id=str(investigation_id),
        customer_data=customer_data,
        alert_data=alert_data,
        research_findings=findings_by_agent.get("research", {}),
        document_findings=findings_by_agent.get("document_analysis", {}),
        regulatory_findings=findings_by_agent.get("regulatory", {}),
        risk_assessment=findings_by_agent.get("risk_assessment", {}),
        network_findings=findings_by_agent.get("network_analysis", {}),
    )

    count = (await db.execute(select(func.count(SARReport.id)))).scalar() or 0
    deadline = datetime.now(timezone.utc) + timedelta(hours=settings.SAR_FILING_WINDOW_HOURS)

    sar = SARReport(
        investigation_id=investigation_id,
        reference_number=_reference_number(count),
        narrative=sar_draft.get("narrative", "SAR narrative pending review."),
        risk_indicators=sar_draft.get("risk_indicators", []),
        sar_payload=sar_draft,
        status=SARStatus.draft.value,
        filing_priority=sar_draft.get("filing_priority", "routine"),
        regulatory_deadline=deadline,
    )
    db.add(sar)
    db.add(AuditLog(
        investigation_id=investigation_id, agent="sar_generation",
        action="sar_drafted", details={"reference_number": sar.reference_number},
    ))
    await db.commit()
    await db.refresh(sar)
    return sar


@router.get("/{sar_id}/pdf")
async def download_sar_pdf(sar_id: UUID, db: AsyncSession = Depends(get_db)):
    """Download the SAR as a regulator-grade PDF document."""
    from backend.services.sar_pdf import build_sar_pdf

    sar = (await db.execute(select(SARReport).where(SARReport.id == sar_id))).scalar_one_or_none()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR report not found")

    inv = (await db.execute(
        select(Investigation).where(Investigation.id == sar.investigation_id)
    )).scalar_one_or_none()
    customer = None
    if inv:
        customer = (await db.execute(
            select(Customer).where(Customer.id == inv.customer_id)
        )).scalar_one_or_none()

    sar_dict = {c.name: getattr(sar, c.name) for c in sar.__table__.columns}
    inv_dict = {c.name: getattr(inv, c.name) for c in inv.__table__.columns} if inv else None
    cust_dict = {c.name: getattr(customer, c.name) for c in customer.__table__.columns} if customer else None

    pdf_bytes = build_sar_pdf(sar_dict, inv_dict, cust_dict)
    filename = f"{sar.reference_number or 'SAR'}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.put("/{sar_id}", response_model=SARResponse)
async def update_sar(sar_id: UUID, update: SARUpdate, db: AsyncSession = Depends(get_db)):
    sar = (await db.execute(select(SARReport).where(SARReport.id == sar_id))).scalar_one_or_none()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR report not found")
    for field, value in update.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(sar, field, value.value if hasattr(value, "value") else value)
    await db.commit()
    await db.refresh(sar)
    return sar


class LifecycleAction(BaseModel):
    actor: str = "analyst"
    reason: str | None = None


async def _transition(sar_id: UUID, new_status: str, action_name: str,
                      body: LifecycleAction, db: AsyncSession,
                      set_fields: dict | None = None) -> SARReport:
    sar = (await db.execute(select(SARReport).where(SARReport.id == sar_id))).scalar_one_or_none()
    if not sar:
        raise HTTPException(status_code=404, detail="SAR report not found")
    sar.status = new_status
    for k, v in (set_fields or {}).items():
        setattr(sar, k, v)
    db.add(AuditLog(
        investigation_id=sar.investigation_id, agent="human", action=action_name,
        details={"sar_id": str(sar_id), "actor": body.actor, "reason": body.reason},
    ))
    await db.commit()
    await db.refresh(sar)
    return sar


@router.post("/{sar_id}/submit", response_model=SARResponse)
async def submit_sar(sar_id: UUID, body: LifecycleAction = LifecycleAction(), db: AsyncSession = Depends(get_db)):
    """Analyst submits a draft for compliance-officer review (maker step)."""
    return await _transition(sar_id, SARStatus.under_review.value, "sar_submitted_for_review", body, db)


@router.post("/{sar_id}/approve", response_model=SARResponse)
async def approve_sar(sar_id: UUID, body: LifecycleAction = LifecycleAction(), db: AsyncSession = Depends(get_db)):
    """Compliance officer approves the SAR (checker step)."""
    return await _transition(sar_id, SARStatus.approved.value, "sar_approved", body, db,
                             set_fields={"reviewed_by": body.actor})


@router.post("/{sar_id}/file", response_model=SARResponse)
async def file_sar(sar_id: UUID, body: LifecycleAction = LifecycleAction(), db: AsyncSession = Depends(get_db)):
    """File the approved SAR with the regulator (NFIU)."""
    now = datetime.now(timezone.utc)
    return await _transition(sar_id, SARStatus.filed.value, "sar_filed_with_nfiu", body, db,
                             set_fields={"submitted_at": now, "filed_at": now})


@router.post("/{sar_id}/reject", response_model=SARResponse)
async def reject_sar(sar_id: UUID, body: LifecycleAction = LifecycleAction(), db: AsyncSession = Depends(get_db)):
    """Reject the SAR back to the analyst with a reason."""
    return await _transition(sar_id, SARStatus.rejected.value, "sar_rejected", body, db,
                             set_fields={"rejection_reason": body.reason})
