import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.models.investigation import Investigation
from backend.models.alert import Alert
from backend.models.customer import Customer
from backend.models.finding import Finding
from backend.models.sar_report import SARReport
from backend.models.audit_log import AuditLog
from backend.models.transaction import Transaction
from backend.graph.state import InvestigationState
from backend.graph.workflow import investigation_graph
from backend.services.event_bus import publish_event

logger = logging.getLogger(__name__)

# Human-readable labels for the live progress stream.
_AGENT_LABELS = {
    "triage": "Triage",
    "research": "Research Agent",
    "document_analysis": "Document Agent",
    "regulatory": "Regulatory Agent",
    "network_analysis": "Network Analysis Agent",
    "risk_assessment": "Risk Assessment Agent",
    "decision": "Decision Engine",
    "sar_generation": "SAR Drafting Agent",
    "auto_close": "Auto-close",
    "escalation": "Escalation",
}


async def run_investigation(investigation_id: UUID, db: AsyncSession):
    """Run the full LangGraph investigation workflow for an investigation."""
    # Load investigation, alert, and customer data
    inv_result = await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )
    investigation = inv_result.scalar_one_or_none()
    if not investigation:
        logger.error(f"Investigation {investigation_id} not found")
        return

    alert_result = await db.execute(
        select(Alert).where(Alert.id == investigation.alert_id)
    )
    alert = alert_result.scalar_one_or_none()

    customer_result = await db.execute(
        select(Customer).where(Customer.id == investigation.customer_id)
    )
    customer = customer_result.scalar_one_or_none()

    # Fetch customer transactions for network analysis
    txn_result = await db.execute(
        select(Transaction)
        .where(Transaction.customer_id == investigation.customer_id)
        .order_by(Transaction.transaction_date.desc())
        .limit(200)
    )
    transactions = txn_result.scalars().all()

    # Update investigation status
    investigation.status = "in_progress"
    investigation.started_at = datetime.now(timezone.utc)
    await db.commit()

    # Log start
    audit = AuditLog(
        investigation_id=investigation_id,
        agent="system",
        action="investigation_started",
        details={"alert_id": str(investigation.alert_id)},
    )
    db.add(audit)
    await db.commit()

    # Build initial state
    alert_data = {
        "id": str(alert.id) if alert else "",
        "type": alert.type if alert else "unknown",
        "source": alert.source if alert else "unknown",
        "priority": alert.priority if alert else "medium",
        "raw_data": alert.raw_data if alert else {},
    }

    customer_data = {
        "id": str(customer.id) if customer else "",
        "name": customer.name if customer else "Unknown",
        "customer_type": customer.customer_type if customer else "individual",
        "jurisdiction": customer.jurisdiction if customer else "NG",
        "risk_rating": customer.risk_rating if customer else "unrated",
        "kyc_data": customer.kyc_data if customer else {},
    }

    # Serialize transactions for the graph state
    transactions_data = [
        {
            "id": str(t.id),
            "amount": t.amount,
            "currency": t.currency,
            "direction": t.direction,
            "transaction_type": t.transaction_type,
            "counterparty_id": str(t.counterparty_id) if t.counterparty_id else None,
            "counterparty_name": t.counterparty_name,
            "counterparty_bank": t.counterparty_bank,
            "counterparty_country": t.counterparty_country,
            "reference": t.reference,
            "channel": t.channel,
            "status": t.status,
            "transaction_date": t.transaction_date.isoformat() if t.transaction_date else "",
        }
        for t in transactions
    ]

    initial_state: InvestigationState = {
        "investigation_id": str(investigation_id),
        "alert_data": alert_data,
        "customer_data": customer_data,
        "transactions": transactions_data,
        "triage_result": None,
        "research_findings": None,
        "document_findings": None,
        "regulatory_findings": None,
        "network_findings": None,
        "risk_assessment": None,
        "risk_level": None,
        "risk_score": None,
        "sar_draft": None,
        "decision": None,
        "errors": [],
        "current_agent": None,
        "status_updates": [],
    }

    try:
        await publish_event(str(investigation_id), {
            "type": "investigation_started",
            "investigation_id": str(investigation_id),
            "customer_name": customer_data.get("name"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        # Stream the LangGraph workflow node-by-node so the UI can show each agent
        # lighting up in real time. astream yields {node_name: state_delta} per step.
        final_state: dict = dict(initial_state)
        async for chunk in investigation_graph.astream(initial_state):
            for node_name, delta in chunk.items():
                if isinstance(delta, dict):
                    final_state.update(delta)
                await publish_event(str(investigation_id), {
                    "type": "agent_completed",
                    "agent": node_name,
                    "label": _AGENT_LABELS.get(node_name, node_name),
                    "risk_score_so_far": final_state.get("risk_score"),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

        # Save findings to database
        await _save_findings(db, investigation_id, final_state)

        # Update investigation with results
        investigation.risk_score = final_state.get("risk_score")
        investigation.risk_level = final_state.get("risk_level")
        investigation.findings_summary = {
            "decision": final_state.get("decision"),
            "risk_factors": final_state.get("risk_assessment", {}).get("risk_factors", []),
            "reasoning_chain": final_state.get("risk_assessment", {}).get("reasoning_chain", []),
            "typologies_detected": [
                t.get("typology") for t in
                final_state.get("network_findings", {}).get("typologies_detected", [])
            ],
            "summary": final_state.get("risk_assessment", {}).get("summary", ""),
        }

        decision = final_state.get("decision", "low")
        if decision == "low":
            investigation.status = "closed"
            investigation.completed_at = datetime.now(timezone.utc)
        elif decision == "medium":
            investigation.status = "escalated"
        else:
            investigation.status = "completed"
            # Create SAR report
            await _create_sar(db, investigation_id, final_state)

        # Mark alert as processed
        if alert:
            alert.processed = True

        await db.commit()

        # Log completion
        audit = AuditLog(
            investigation_id=investigation_id,
            agent="system",
            action="investigation_completed",
            details={
                "risk_score": final_state.get("risk_score"),
                "risk_level": final_state.get("risk_level"),
                "decision": final_state.get("decision"),
                "typologies": [
                    t.get("typology") for t in
                    final_state.get("network_findings", {}).get("typologies_detected", [])
                ],
            },
        )
        db.add(audit)
        await db.commit()

        logger.info(
            f"Investigation {investigation_id} completed: "
            f"risk={final_state.get('risk_score')}, decision={final_state.get('decision')}"
        )

        await publish_event(str(investigation_id), {
            "type": "investigation_complete",
            "investigation_id": str(investigation_id),
            "risk_score": final_state.get("risk_score"),
            "risk_level": final_state.get("risk_level"),
            "decision": final_state.get("decision"),
            "status": investigation.status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    except Exception as e:
        logger.error(f"Investigation {investigation_id} failed: {e}")
        investigation.status = "escalated"
        investigation.findings_summary = {"error": str(e)}
        await publish_event(str(investigation_id), {
            "type": "investigation_complete",
            "investigation_id": str(investigation_id),
            "error": str(e),
            "status": "escalated",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        audit = AuditLog(
            investigation_id=investigation_id,
            agent="system",
            action="investigation_error",
            details={"error": str(e)},
        )
        db.add(audit)
        await db.commit()


async def _save_findings(db: AsyncSession, investigation_id: UUID, state: dict):
    """Save agent findings to the database."""
    agent_findings = [
        ("research", state.get("research_findings")),
        ("document_analysis", state.get("document_findings")),
        ("regulatory", state.get("regulatory_findings")),
        ("network_analysis", state.get("network_findings")),
        ("risk_assessment", state.get("risk_assessment")),
    ]

    for agent_type, findings in agent_findings:
        if findings:
            # For network findings, store graph data separately
            evidence = findings.copy()
            if agent_type == "network_analysis":
                # Keep graph in evidence but remove from confidence score
                pass

            finding = Finding(
                investigation_id=investigation_id,
                agent_type=agent_type,
                finding_type=f"{agent_type}_report",
                evidence=evidence,
                confidence_score=findings.get("confidence_score", 0.5),
            )
            db.add(finding)

            # Log each agent's work
            audit = AuditLog(
                investigation_id=investigation_id,
                agent=agent_type,
                action=f"{agent_type}_completed",
                details={"has_findings": True},
            )
            db.add(audit)

    await db.flush()


async def _create_sar(db: AsyncSession, investigation_id: UUID, state: dict):
    """Create a SAR report from investigation findings."""
    sar_draft = state.get("sar_draft", {})
    if not sar_draft:
        return

    sar = SARReport(
        investigation_id=investigation_id,
        narrative=sar_draft.get("narrative", "SAR narrative pending review."),
        risk_indicators=sar_draft.get("risk_indicators", []),
        status="draft",
    )
    db.add(sar)

    audit = AuditLog(
        investigation_id=investigation_id,
        agent="sar_generation",
        action="sar_draft_created",
        details={"filing_priority": sar_draft.get("filing_priority", "routine")},
    )
    db.add(audit)
    await db.flush()
