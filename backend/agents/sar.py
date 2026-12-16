import json
import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.prompts import SAR_AGENT_PROMPT
from backend.services.tracing import mark_fallback, tool

logger = logging.getLogger(__name__)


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
    ) -> dict[str, Any]:
        """Generate a Suspicious Activity Report draft."""
        prompt = f"""Generate a Suspicious Activity Report (SAR) draft for the following investigation:

INVESTIGATION ID: {investigation_id}

CUSTOMER DATA:
{json.dumps(customer_data, indent=2, default=str)}

ALERT DATA:
{json.dumps(alert_data, indent=2, default=str)}

RESEARCH FINDINGS:
{json.dumps(research_findings, indent=2, default=str)}

DOCUMENT FINDINGS:
{json.dumps(document_findings, indent=2, default=str)}

REGULATORY FINDINGS:
{json.dumps(regulatory_findings, indent=2, default=str)}

RISK ASSESSMENT:
{json.dumps(risk_assessment, indent=2, default=str)}

Draft a comprehensive SAR following NFIU/CBN reporting standards.
Include subject information, activity description, narrative, and supporting evidence.
Provide the SAR as structured JSON."""

        sar_draft = await self.query_llm_json(prompt)

        # If LLM failed, generate a template SAR
        if sar_draft.get("parse_error") or not isinstance(sar_draft.get("narrative"), str) \
                or not sar_draft.get("narrative", "").strip():
            if sar_draft.get("mode") != "mock" and not sar_draft.get("parse_error"):
                mark_fallback("llm_output_missing_fields")
            sar_draft = self._template_sar(
                investigation_id, customer_data, alert_data, risk_assessment
            )

        sar_draft["investigation_id"] = investigation_id
        sar_draft["generated_at"] = datetime.now(timezone.utc).isoformat()
        sar_draft["status"] = "draft"

        return sar_draft

    @tool(
        "template.sar_draft",
        args=lambda investigation_id, customer_data, alert_data, risk_assessment: {
            "subject": customer_data.get("name"), "risk_score": risk_assessment.get("risk_score"),
        },
        result=lambda r: {"filing_priority": r.get("filing_priority"), "narrative_chars": len(r.get("narrative", ""))},
    )
    def _template_sar(
        self,
        investigation_id: str,
        customer_data: dict,
        alert_data: dict,
        risk_assessment: dict,
    ) -> dict:
        """Generate a template SAR when LLM is unavailable."""
        risk_factors = risk_assessment.get("risk_factors", [])
        risk_score = risk_assessment.get("risk_score", 0)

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
            "recommended_actions": ["File STR with NFIU", "Enhance monitoring", "Review related accounts"],
            "filing_priority": "urgent" if risk_score >= 75 else "expedited" if risk_score >= 50 else "routine",
        }
