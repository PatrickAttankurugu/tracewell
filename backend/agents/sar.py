import json
import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.context import for_prompt, transaction_rows
from backend.agents.prompts import SAR_AGENT_PROMPT
from backend.services.tracing import mark_fallback, tool

logger = logging.getLogger(__name__)

# Transactions listed in the template narrative.
TEMPLATE_TRANSACTION_ROWS = 12


class SARAgent(BaseAgent):
    def __init__(self):
        super().__init__("SARAgent", SAR_AGENT_PROMPT)

    async def generate(
        self,
        investigation_id: str,
        customer_data: dict,
        alert_data: dict,
        research_findings: dict,
        document_findings: dict,
        regulatory_findings: dict,
        risk_assessment: dict,
        network_findings: dict | None = None,
        transactions: list[dict] | None = None,
    ) -> dict[str, Any]:
        """Draft a Suspicious Activity Report for a person to review and sign off.

        The draft is given the transactions and the typology evidence. A SAR has to say
        what happened, when and for how much, and before this the agent only saw the
        risk score and the other agents' summaries.
        """
        network_findings = network_findings or {}
        transactions = transactions or []
        prompt = f"""Draft a Suspicious Activity Report for this investigation. A person will review it before anything is filed.

INVESTIGATION ID: {investigation_id}

CUSTOMER: {for_prompt(customer_data)}

ALERT: {for_prompt(alert_data)}

TRANSACTIONS ({len(transactions)}, oldest first):
{json.dumps(transaction_rows(transactions), default=str)}

TYPOLOGIES DETECTED BY THE RULE ENGINE, WITH EVIDENCE:
{for_prompt({"typologies": network_findings.get("typologies_detected", [])})}

WATCHLIST AND RESEARCH FINDINGS: {for_prompt(research_findings)}

KYC DOCUMENT FINDINGS: {for_prompt(document_findings)}

REGULATORY FINDINGS: {for_prompt(regulatory_findings)}

RISK ASSESSMENT: {for_prompt(risk_assessment)}

Write the narrative from the facts above only: who, what, when, how much, through which
counterparties and countries, and why it is suspicious. Name the typology. Quote amounts,
dates and counterparty names exactly as given. If a fact is not in the data, do not state it.
Provide the SAR as structured JSON."""

        sar_draft = await self.query_llm_json(prompt)

        # If LLM failed, generate a template SAR
        if sar_draft.get("parse_error") or not isinstance(sar_draft.get("narrative"), str) \
                or not sar_draft.get("narrative", "").strip():
            if sar_draft.get("mode") != "mock" and not sar_draft.get("parse_error"):
                mark_fallback("llm_output_missing_fields")
            sar_draft = self._template_sar(
                investigation_id, customer_data, alert_data, risk_assessment,
                network_findings, transactions,
            )

        sar_draft["investigation_id"] = investigation_id
        sar_draft["generated_at"] = datetime.now(timezone.utc).isoformat()
        sar_draft["status"] = "draft"

        return sar_draft

    @tool(
        "template.sar_draft",
        args=lambda investigation_id, customer_data, alert_data, risk_assessment, network_findings=None, transactions=None: {
            "subject": customer_data.get("name"), "risk_score": risk_assessment.get("risk_score"),
            "transactions": len(transactions or []),
        },
        result=lambda r: {"filing_priority": r.get("filing_priority"), "narrative_chars": len(r.get("narrative", ""))},
    )
    def _template_sar(
        self,
        investigation_id: str,
        customer_data: dict,
        alert_data: dict,
        risk_assessment: dict,
        network_findings: dict | None = None,
        transactions: list[dict] | None = None,
    ) -> dict:
        """Template SAR for when no model is available. Built from the same facts the
        model would get: risk factors, typology evidence and the transactions."""
        risk_factors = risk_assessment.get("risk_factors", [])
        risk_score = risk_assessment.get("risk_score", 0)
        typologies = (network_findings or {}).get("typologies_detected", [])
        rows = transaction_rows(transactions, TEMPLATE_TRANSACTION_ROWS)

        narrative = (
            f"This Suspicious Activity Report is filed regarding {customer_data.get('name', 'Unknown')} "
            f"(Customer Type: {customer_data.get('customer_type', 'Unknown')}, "
            f"Jurisdiction: {customer_data.get('jurisdiction', 'Unknown')}). "
            f"\n\n"
            f"An alert of type '{alert_data.get('type', 'Unknown')}' was generated "
            f"with priority '{alert_data.get('priority', 'Unknown')}'. "
            f"\n\n"
            f"Investigation findings indicate a risk score of {risk_score}/100. "
            f"The following risk factors were identified:\n"
        )

        for factor in risk_factors:
            narrative += f"- {factor.get('factor', '')}: {factor.get('evidence', '')}\n"

        if typologies:
            narrative += "\nTypologies detected by the rule engine:\n"
            for t in typologies:
                narrative += f"- {t.get('typology', '')}: {t.get('description', '')}\n"

        if rows:
            total = len(transactions or [])
            shown = "" if total <= len(rows) else f" (first {len(rows)} of {total})"
            narrative += f"\nTransactions reviewed{shown}:\n"
            for r in rows:
                narrative += (
                    f"- {r['date'][:10]} {r['direction']} {r['currency']} {r['amount']:,} "
                    f"{'from' if r['direction'] == 'inbound' else 'to'} {r['counterparty'] or 'unknown'}"
                    f"{' (' + r['country'] + ')' if r['country'] else ''}\n"
                )

        narrative += (
            f"\n"
            f"Based on the investigation findings, this activity warrants further review "
            f"and potential reporting to the Nigerian Financial Intelligence Unit (NFIU)."
        )

        return {
            "subject_info": {
                "name": customer_data.get("name", "Unknown"),
                "customer_type": customer_data.get("customer_type", "Unknown"),
                "jurisdiction": customer_data.get("jurisdiction", "Unknown"),
            },
            "activity_description": f"Alert type: {alert_data.get('type', 'Unknown')}",
            "narrative": narrative,
            "evidence_summary": [f.get("evidence", "") for f in risk_factors],
            "risk_indicators": [f.get("factor", "") for f in risk_factors],
            "typologies": [t.get("typology", "") for t in typologies],
            "recommended_actions": ["File STR with NFIU", "Enhance monitoring", "Review related accounts"],
            "filing_priority": "urgent" if risk_score >= 75 else "expedited" if risk_score >= 50 else "routine",
        }
