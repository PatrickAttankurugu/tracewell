import json
import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.prompts import RISK_ASSESSMENT_PROMPT

logger = logging.getLogger(__name__)


class RiskAssessmentAgent(BaseAgent):
    def __init__(self):
        super().__init__("RiskAssessmentAgent", RISK_ASSESSMENT_PROMPT)

    async def assess(
        self,
        research_findings: dict,
        document_findings: dict,
        regulatory_findings: dict,
        customer_data: dict,
        alert_data: dict,
    ) -> dict[str, Any]:
        """Synthesize all findings into a risk assessment."""
        prompt = f"""Synthesize the following investigation findings into a comprehensive risk assessment:

CUSTOMER DATA:
{json.dumps(customer_data, indent=2, default=str)}

ALERT DATA:
{json.dumps(alert_data, indent=2, default=str)}

RESEARCH AGENT FINDINGS:
{json.dumps(research_findings, indent=2, default=str)}

DOCUMENT AGENT FINDINGS:
{json.dumps(document_findings, indent=2, default=str)}

REGULATORY AGENT FINDINGS:
{json.dumps(regulatory_findings, indent=2, default=str)}

Calculate a risk score (0-100) and provide:
1. Risk level classification
2. Weighted risk factors
3. Explainable reasoning chain
4. Recommendation (auto_close, escalate, or sar_required)
Provide your assessment as structured JSON."""

        assessment = await self.query_llm_json(prompt)

        # If LLM failed, calculate a rule-based score
        if assessment.get("parse_error") or "risk_score" not in assessment:
            assessment = self._rule_based_assessment(
                research_findings, document_findings, regulatory_findings,
                customer_data, alert_data,
            )

        assessment["agent"] = "risk_assessment"
        assessment["timestamp"] = datetime.now(timezone.utc).isoformat()

        return assessment

    def _rule_based_assessment(
        self,
        research_findings: dict,
        document_findings: dict,
        regulatory_findings: dict,
        customer_data: dict,
        alert_data: dict,
    ) -> dict:
        """Fallback rule-based risk scoring."""
        score = 0
        risk_factors = []

        # Research factors
        sanctions = research_findings.get("local_watchlist_check", {}).get("sanctions_hits", [])
        pep = research_findings.get("local_watchlist_check", {}).get("pep_hits", [])

        if sanctions:
            score += 40
            risk_factors.append({
                "factor": "Sanctions list match",
                "weight": 40,
                "evidence": f"{len(sanctions)} potential sanctions matches",
            })
        if pep:
            score += 20
            risk_factors.append({
                "factor": "PEP match",
                "weight": 20,
                "evidence": f"{len(pep)} potential PEP matches",
            })

        # Document factors
        doc_checks = document_findings.get("local_consistency_checks", [])
        for check in doc_checks:
            if check.get("severity") == "high":
                score += 15
                risk_factors.append({
                    "factor": f"Document issue: {check['check']}",
                    "weight": 15,
                    "evidence": check.get("detail", ""),
                })

        # Regulatory factors
        reg_check = regulatory_findings.get("local_regulatory_check", {})
        if reg_check.get("due_diligence_level") == "EDD":
            score += 10
            risk_factors.append({
                "factor": "Enhanced Due Diligence required",
                "weight": 10,
                "evidence": "; ".join(reg_check.get("edd_triggers", [])),
            })

        # Alert priority factor
        priority = alert_data.get("priority", "medium")
        priority_scores = {"low": 0, "medium": 5, "high": 15, "critical": 25}
        p_score = priority_scores.get(priority, 5)
        if p_score > 0:
            score += p_score
            risk_factors.append({
                "factor": f"Alert priority: {priority}",
                "weight": p_score,
                "evidence": f"Alert classified as {priority} priority",
            })

        # Cap at 100
        score = min(score, 100)

        # Determine level
        if score >= 75:
            level = "critical"
            recommendation = "sar_required"
        elif score >= 50:
            level = "high"
            recommendation = "sar_required"
        elif score >= 25:
            level = "medium"
            recommendation = "escalate"
        else:
            level = "low"
            recommendation = "auto_close"

        return {
            "risk_score": score,
            "risk_level": level,
            "risk_factors": risk_factors,
            "reasoning_chain": [
                f"Base score from {len(risk_factors)} risk factors",
                f"Sanctions check: {'positive' if sanctions else 'clear'}",
                f"PEP check: {'positive' if pep else 'clear'}",
                f"Document checks: {len([c for c in doc_checks if c.get('severity') == 'high'])} high severity issues",
                f"Due diligence level: {reg_check.get('due_diligence_level', 'SDD')}",
                f"Final risk score: {score}/100 ({level})",
            ],
            "recommendation": recommendation,
            "summary": f"Risk assessment completed with score {score}/100 ({level}). Recommendation: {recommendation}.",
        }
