"""Seed the database with sample data for demo purposes."""
import asyncio
import uuid
from datetime import datetime, timezone

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import engine, async_session, Base
from backend.models import *  # noqa


async def seed():
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as db:
        # Create sample customers
        customers = [
            Customer(
                id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
                name="Adebayo Ogunlesi",
                customer_type="individual",
                jurisdiction="NG",
                risk_rating="medium",
                kyc_data={
                    "id_document": "NIN-12345678901",
                    "proof_of_address": "utility_bill_2025.pdf",
                    "date_of_birth": "1985-03-15",
                    "occupation": "Business Executive",
                    "document_name": "Adebayo Ogunlesi",
                },
            ),
            Customer(
                id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
                name="Golden Horizon Trading LLC",
                customer_type="corporate",
                jurisdiction="NG",
                risk_rating="high",
                kyc_data={
                    "registration_number": "RC-987654",
                    "registered_address": "123 Marina Street, Lagos",
                    "directors": ["Ahmed Al-Rashid", "Fatima Hassan"],
                    "business_type": "Import/Export",
                    "incorporation_date": "2020-01-15",
                },
            ),
            Customer(
                id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
                name="Chidinma Eze",
                customer_type="individual",
                jurisdiction="NG",
                risk_rating="low",
                kyc_data={
                    "id_document": "NIN-98765432101",
                    "proof_of_address": "bank_statement_2025.pdf",
                    "date_of_birth": "1992-07-22",
                    "occupation": "Software Engineer",
                    "document_name": "Chidinma Eze",
                },
            ),
            Customer(
                id=uuid.UUID("44444444-4444-4444-4444-444444444444"),
                name="Emeka Okafor",
                customer_type="individual",
                jurisdiction="NG",
                risk_rating="unrated",
                kyc_data={
                    "id_document": "NIN-55566677788",
                    "date_of_birth": "1970-11-02",
                    "occupation": "Retired Government Official",
                    "document_name": "Emeka Okafor",
                },
            ),
            Customer(
                id=uuid.UUID("55555555-5555-5555-5555-555555555555"),
                name="Kwame Mensah Import-Export Ltd",
                customer_type="corporate",
                jurisdiction="GH",
                risk_rating="medium",
                kyc_data={
                    "registration_number": "GH-BN-445566",
                    "registered_address": "45 Independence Ave, Accra",
                    "directors": ["Kwame Mensah", "Ama Mensah"],
                    "business_type": "Commodity Trading",
                },
            ),
        ]

        for c in customers:
            db.add(c)
        await db.flush()

        # Create sample alerts
        alerts = [
            Alert(
                type="transaction_monitoring",
                source="Core Banking System",
                customer_id=customers[0].id,
                raw_data={
                    "transaction_amount": 15000000,
                    "currency": "NGN",
                    "transaction_type": "wire_transfer",
                    "destination": "offshore_account",
                    "description": "Large wire transfer to high-risk jurisdiction",
                },
                priority="high",
            ),
            Alert(
                type="onboarding_screening",
                source="KYC System",
                customer_id=customers[1].id,
                raw_data={
                    "screening_type": "name_screening",
                    "match_details": "Director name matches sanctions list entry",
                    "match_score": 0.92,
                },
                priority="critical",
            ),
            Alert(
                type="periodic_review",
                source="Compliance System",
                customer_id=customers[2].id,
                raw_data={
                    "review_type": "annual_review",
                    "last_review_date": "2025-01-15",
                    "changes_detected": "none",
                },
                priority="low",
            ),
            Alert(
                type="transaction_monitoring",
                source="Transaction Monitoring System",
                customer_id=customers[3].id,
                raw_data={
                    "pattern": "structuring",
                    "transactions": [
                        {"amount": 4900000, "date": "2026-02-15"},
                        {"amount": 4800000, "date": "2026-02-16"},
                        {"amount": 4950000, "date": "2026-02-17"},
                    ],
                    "description": "Multiple transactions just below reporting threshold",
                },
                priority="high",
            ),
            Alert(
                type="manual_referral",
                source="Branch Manager",
                customer_id=customers[4].id,
                raw_data={
                    "referral_reason": "Unusual trade documents with inconsistent pricing",
                    "branch": "Accra Main Branch",
                    "trade_value_usd": 500000,
                },
                priority="medium",
            ),
        ]

        for a in alerts:
            db.add(a)
        await db.flush()

        # Create investigations for each alert
        investigations = []
        statuses = ["completed", "in_progress", "closed", "escalated", "pending"]
        risk_scores = [72.5, 88.0, 12.0, 65.0, None]
        risk_levels = ["high", "critical", "low", "high", None]

        for i, (alert, status, score, level) in enumerate(
            zip(alerts, statuses, risk_scores, risk_levels)
        ):
            inv = Investigation(
                alert_id=alert.id,
                customer_id=alert.customer_id,
                status=status,
                risk_score=score,
                risk_level=level,
                started_at=datetime(2026, 2, 28, 10 + i, 0, 0, tzinfo=timezone.utc) if status != "pending" else None,
                completed_at=datetime(2026, 2, 28, 10 + i, 30, 0, tzinfo=timezone.utc) if status in ("completed", "closed") else None,
                findings_summary={
                    "decision": "sar_required" if score and score >= 50 else "auto_close" if score and score < 25 else "escalate",
                    "summary": f"Investigation for {customers[i].name}",
                } if score else None,
            )
            db.add(inv)
            investigations.append(inv)
        await db.flush()

        # Create sample findings for completed investigations
        for inv in investigations[:2]:
            findings = [
                Finding(
                    investigation_id=inv.id,
                    agent_type="research",
                    finding_type="research_report",
                    evidence={
                        "sanctions_matches": [],
                        "pep_matches": [{"name": "Match found", "confidence": 0.85}] if inv.risk_score and inv.risk_score > 70 else [],
                        "adverse_media": [],
                        "summary": "Research analysis completed",
                    },
                    confidence_score=0.85,
                ),
                Finding(
                    investigation_id=inv.id,
                    agent_type="document_analysis",
                    finding_type="document_report",
                    evidence={
                        "consistency_checks": [{"check": "name_match", "status": "pass"}],
                        "anomalies": [],
                        "summary": "Document analysis completed",
                    },
                    confidence_score=0.90,
                ),
                Finding(
                    investigation_id=inv.id,
                    agent_type="regulatory",
                    finding_type="regulatory_report",
                    evidence={
                        "due_diligence_level": "EDD" if inv.risk_score and inv.risk_score > 70 else "CDD",
                        "compliance_gaps": [],
                        "summary": "Regulatory check completed",
                    },
                    confidence_score=0.88,
                ),
                Finding(
                    investigation_id=inv.id,
                    agent_type="risk_assessment",
                    finding_type="risk_report",
                    evidence={
                        "risk_score": inv.risk_score,
                        "risk_level": inv.risk_level,
                        "risk_factors": [
                            {"factor": "Transaction pattern", "weight": 30, "evidence": "Unusual patterns detected"},
                        ],
                        "summary": f"Risk score: {inv.risk_score}/100",
                    },
                    confidence_score=0.92,
                ),
            ]
            for f in findings:
                db.add(f)

        await db.flush()

        # Create a sample SAR for the high-risk investigation
        sar = SARReport(
            investigation_id=investigations[0].id,
            narrative=(
                "This Suspicious Activity Report is filed regarding Adebayo Ogunlesi "
                "(Individual, Nigeria). A transaction monitoring alert was triggered for a "
                "large wire transfer of NGN 15,000,000 to an offshore account. "
                "\n\n"
                "Investigation findings indicate a risk score of 72.5/100 (High). "
                "The customer's transaction pattern shows unusual activity including "
                "large transfers to high-risk jurisdictions. Enhanced Due Diligence review "
                "is recommended.\n\n"
                "Based on the investigation findings, this activity warrants reporting "
                "to the Nigerian Financial Intelligence Unit (NFIU)."
            ),
            risk_indicators=["Large offshore transfer", "High-risk jurisdiction", "Unusual pattern"],
            status="draft",
        )
        db.add(sar)

        # Create audit logs
        for inv in investigations:
            if inv.status != "pending":
                logs = [
                    AuditLog(
                        investigation_id=inv.id,
                        agent="system",
                        action="investigation_started",
                        details={"alert_type": alerts[investigations.index(inv)].type},
                    ),
                    AuditLog(
                        investigation_id=inv.id,
                        agent="triage",
                        action="triage_completed",
                        details={"triage_score": 3},
                    ),
                    AuditLog(
                        investigation_id=inv.id,
                        agent="research",
                        action="research_completed",
                        details={"has_findings": True},
                    ),
                    AuditLog(
                        investigation_id=inv.id,
                        agent="document_analysis",
                        action="document_analysis_completed",
                        details={"has_findings": True},
                    ),
                    AuditLog(
                        investigation_id=inv.id,
                        agent="regulatory",
                        action="regulatory_completed",
                        details={"has_findings": True},
                    ),
                    AuditLog(
                        investigation_id=inv.id,
                        agent="risk_assessment",
                        action="risk_assessment_completed",
                        details={"risk_score": inv.risk_score},
                    ),
                ]
                if inv.status in ("completed", "closed"):
                    logs.append(
                        AuditLog(
                            investigation_id=inv.id,
                            agent="system",
                            action="investigation_completed",
                            details={"decision": inv.findings_summary.get("decision") if inv.findings_summary else "unknown"},
                        )
                    )
                for log in logs:
                    db.add(log)

        await db.commit()
        print("Database seeded successfully!")
        print(f"  - {len(customers)} customers")
        print(f"  - {len(alerts)} alerts")
        print(f"  - {len(investigations)} investigations")
        print(f"  - 1 SAR report")


if __name__ == "__main__":
    asyncio.run(seed())
