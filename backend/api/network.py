from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.transaction import Transaction
from backend.models.customer import Customer
from backend.models.finding import Finding

router = APIRouter(prefix="/api/v1/network", tags=["Network Analysis"])


@router.get("/graph/{customer_id}")
async def get_customer_graph(customer_id: UUID, db: AsyncSession = Depends(get_db)):
    """Get transaction network graph for a customer."""
    # Verify customer exists
    customer_result = await db.execute(select(Customer).where(Customer.id == customer_id))
    customer = customer_result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Get transactions
    txn_result = await db.execute(
        select(Transaction)
        .where(Transaction.customer_id == customer_id)
        .order_by(Transaction.transaction_date.desc())
        .limit(200)
    )
    transactions = txn_result.scalars().all()

    # Build graph
    nodes = {}
    edges = []

    # Subject node
    nodes[str(customer_id)] = {
        "id": str(customer_id),
        "label": customer.name,
        "type": "subject",
        "risk_rating": customer.risk_rating,
        "customer_type": customer.customer_type,
    }

    for txn in transactions:
        cp_name = txn.counterparty_name or "Unknown"
        cp_id = str(txn.counterparty_id) if txn.counterparty_id else f"ext_{cp_name.lower().replace(' ', '_')}"

        if cp_id not in nodes:
            nodes[cp_id] = {
                "id": cp_id,
                "label": cp_name,
                "type": "counterparty",
                "country": txn.counterparty_country or "",
                "bank": txn.counterparty_bank or "",
                "transaction_count": 0,
                "total_volume": 0,
            }
        nodes[cp_id]["transaction_count"] = nodes[cp_id].get("transaction_count", 0) + 1
        nodes[cp_id]["total_volume"] = nodes[cp_id].get("total_volume", 0) + txn.amount

        source = str(customer_id) if txn.direction == "outbound" else cp_id
        target = cp_id if txn.direction == "outbound" else str(customer_id)

        edges.append({
            "id": str(txn.id),
            "source": source,
            "target": target,
            "amount": txn.amount,
            "currency": txn.currency,
            "date": txn.transaction_date.isoformat() if txn.transaction_date else "",
            "type": txn.transaction_type,
            "direction": txn.direction,
        })

    return {
        "customer_id": str(customer_id),
        "customer_name": customer.name,
        "nodes": list(nodes.values()),
        "edges": edges,
        "stats": {
            "total_transactions": len(transactions),
            "total_volume": sum(t.amount for t in transactions),
            "unique_counterparties": len(nodes) - 1,
            "inbound_volume": sum(t.amount for t in transactions if t.direction == "inbound"),
            "outbound_volume": sum(t.amount for t in transactions if t.direction == "outbound"),
        },
    }


@router.get("/transactions/{customer_id}")
async def get_customer_transactions(
    customer_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """Get transactions for a customer."""
    customer_result = await db.execute(select(Customer).where(Customer.id == customer_id))
    if not customer_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Customer not found")

    query = (
        select(Transaction)
        .where(Transaction.customer_id == customer_id)
        .order_by(Transaction.transaction_date.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    transactions = result.scalars().all()

    count_result = await db.execute(
        select(func.count(Transaction.id)).where(Transaction.customer_id == customer_id)
    )
    total = count_result.scalar() or 0

    return {
        "transactions": [
            {
                "id": str(t.id),
                "amount": t.amount,
                "currency": t.currency,
                "direction": t.direction,
                "transaction_type": t.transaction_type,
                "counterparty_name": t.counterparty_name,
                "counterparty_bank": t.counterparty_bank,
                "counterparty_country": t.counterparty_country,
                "channel": t.channel,
                "status": t.status,
                "reference": t.reference,
                "transaction_date": t.transaction_date.isoformat() if t.transaction_date else "",
            }
            for t in transactions
        ],
        "total": total,
    }


@router.get("/investigation/{investigation_id}/graph")
async def get_investigation_graph(investigation_id: UUID, db: AsyncSession = Depends(get_db)):
    """Get the network graph from investigation findings."""
    finding_result = await db.execute(
        select(Finding).where(
            Finding.investigation_id == investigation_id,
            Finding.agent_type == "network_analysis",
        )
    )
    finding = finding_result.scalar_one_or_none()

    if not finding or not finding.evidence:
        raise HTTPException(status_code=404, detail="No network analysis found for this investigation")

    evidence = finding.evidence
    return {
        "graph": evidence.get("graph", {"nodes": [], "edges": []}),
        "typologies": evidence.get("typologies_detected", []),
        "network_stats": evidence.get("network_stats", {}),
        "risk_contribution": evidence.get("risk_score_contribution", 0),
    }
