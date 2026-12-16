import json
import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.prompts import RISK_ASSESSMENT_PROMPT
from backend.services.tracing import mark_fallback, tool

logger = logging.getLogger(__name__)


def _usable_assessment(assessment: dict) -> bool:
    """An LLM assessment is used only if it carries a numeric 0-100 score."""
    if assessment.get("parse_error"):
        return False
    score = assessment.get("risk_score")
    return isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 100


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
        network_findings: dict | None = None,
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

NETWORK ANALYSIS FINDINGS:
{json.dumps(network_findings or {}, indent=2, default=str)}

Calculate a risk score (0-100) and provide:
1. Risk level classification
2. Weighted risk factors with explainable reasoning
3. Reasoning chain showing step-by-step how you reached the score
4. Recommendation (auto_close, escalate, or sar_required)
Provide your assessment as structured JSON."""

        assessment = await self.query_llm_json(prompt)

        # If LLM failed, calculate a rule-based score
        if not _usable_assessment(assessment):
            if assessment.get("mode") != "mock" and not assessment.get("parse_error"):
                mark_fallback("llm_output_missing_fields")
            assessment = self._rule_based_assessment(
                research_findings, document_findings, regulatory_findings,
                customer_data, alert_data, network_findings or {},
            )

        assessment["agent"] = "risk_assessment"
        assessment["timestamp"] = datetime.now(timezone.utc).isoformat()

        return assessment

    @tool(
        "rules.risk_scoring",
        args=lambda **kw: {"priority": kw.get("alert_data", {}).get("priority")},
        result=lambda r: {"risk_score": r.get("risk_score"), "risk_level": r.get("risk_level"),
                          "factors": len(r.get("risk_factors", []))},
    )
    def _rule_based_assessment(
        self,
        research_findings: dict,
        document_findings: dict,
        regulatory_findings: dict,
        customer_data: dict,
        alert_data: dict,
        network_findings: dict | None = None,
    ) -> dict:
        """Fallback rule-based risk scoring with explainable reasoning."""
        score = 0
        risk_factors = []
        reasoning_chain = []

        # --- Research factors ---
        sanctions = research_findings.get("local_watchlist_check", {}).get("sanctions_hits", [])
        pep = research_findings.get("local_watchlist_check", {}).get("pep_hits", [])

        if sanctions:
            weight = 40
            score += weight
            risk_factors.append({
                "factor": "Sanctions list match",
                "weight": weight,
                "evidence": f"{len(sanctions)} potential sanctions matches found",
                "category": "watchlist",
                "severity": "critical",
            })
            reasoning_chain.append(f"CRITICAL: {len(sanctions)} sanctions match(es) detected (+{weight} points)")

        if pep:
            weight = 20
            score += weight
            risk_factors.append({
                "factor": "PEP match",
                "weight": weight,
                "evidence": f"{len(pep)} potential PEP matches found",
                "category": "watchlist",
                "severity": "high",
            })
            reasoning_chain.append(f"HIGH: {len(pep)} PEP match(es) detected (+{weight} points)")

        if not sanctions and not pep:
            reasoning_chain.append("CLEAR: No sanctions or PEP matches found")

        # --- Document factors ---
        doc_checks = document_findings.get("local_consistency_checks", [])
        high_severity_docs = [c for c in doc_checks if c.get("severity") == "high"]
        for check in high_severity_docs:
            weight = 15
            score += weight
            risk_factors.append({
                "factor": f"Document issue: {check['check']}",
                "weight": weight,
                "evidence": check.get("detail", ""),
                "category": "document",
                "severity": "high",
            })
            reasoning_chain.append(f"HIGH: Document issue - {check['check']} (+{weight} points)")

        medium_docs = [c for c in doc_checks if c.get("severity") == "medium"]
        for check in medium_docs:
            weight = 5
            score += weight
            risk_factors.append({
                "factor": f"Document gap: {check['check']}",
                "weight": weight,
                "evidence": check.get("detail", ""),
                "category": "document",
                "severity": "medium",
            })

        if not high_severity_docs and not medium_docs:
            reasoning_chain.append("CLEAR: All document checks passed")

        # --- Regulatory factors ---
        reg_check = regulatory_findings.get("local_regulatory_check", {})
        dd_level = reg_check.get("due_diligence_level", "SDD")
        if dd_level == "EDD":
            weight = 10
            score += weight
            edd_reasons = "; ".join(reg_check.get("edd_triggers", []))
            risk_factors.append({
                "factor": "Enhanced Due Diligence required",
                "weight": weight,
                "evidence": edd_reasons,
                "category": "regulatory",
                "severity": "medium",
            })
            reasoning_chain.append(f"MEDIUM: EDD required - {edd_reasons} (+{weight} points)")
        else:
            reasoning_chain.append(f"INFO: Due diligence level: {dd_level}")

        # --- Network analysis factors (NEW) ---
        if network_findings:
            typologies = network_findings.get("typologies_detected", [])
            network_contribution = network_findings.get("risk_score_contribution", 0)

            for typology in typologies:
                severity = typology.get("severity", "medium")
                typology_name = typology.get("typology", "unknown")
                severity_weights = {"critical": 25, "high": 15, "medium": 8}
                weight = severity_weights.get(severity, 8)

                risk_factors.append({
                    "factor": f"Network typology: {typology_name}",
                    "weight": weight,
                    "evidence": typology.get("description", ""),
                    "category": "network_analysis",
                    "severity": severity,
                })
                reasoning_chain.append(
                    f"{severity.upper()}: Transaction typology '{typology_name}' detected (+{weight} points)"
                )

            score += network_contribution

            stats = network_findings.get("network_stats", {})
            if stats:
                reasoning_chain.append(
                    f"INFO: Network has {stats.get('total_transactions', 0)} transactions, "
                    f"{stats.get('unique_counterparties', 0)} counterparties, "
                    f"{stats.get('unique_countries', 0)} countries"
                )

        # --- Alert priority factor ---
        priority = alert_data.get("priority", "medium")
        priority_scores = {"low": 0, "medium": 5, "high": 15, "critical": 25}
        p_score = priority_scores.get(priority, 5)
        if p_score > 0:
            score += p_score
            risk_factors.append({
                "factor": f"Alert priority: {priority}",
                "weight": p_score,
                "evidence": f"Alert classified as {priority} priority",
                "category": "alert",
                "severity": priority,
            })
            reasoning_chain.append(f"INFO: Alert priority '{priority}' (+{p_score} points)")

        # Cap at 100
        score = min(score, 100)

        # Determine level. Bands are shared with the decision node (backend/graph/policy.py)
        # so the recommendation and the route always agree.
        from backend.graph.policy import ESCALATE_THRESHOLD, SAR_THRESHOLD

        if score >= 75:
            level = "critical"
            recommendation = "sar_required"
        elif score >= SAR_THRESHOLD:
            level = "high"
            recommendation = "sar_required"
        elif score >= ESCALATE_THRESHOLD:
            level = "medium"
            recommendation = "escalate"
        else:
            level = "low"
            recommendation = "auto_close"

        reasoning_chain.append(f"FINAL: Risk score {score}/100 -> Level: {level} -> Recommendation: {recommendation}")

        return {
            "risk_score": score,
            "risk_level": level,
            "risk_factors": risk_factors,
            "reasoning_chain": reasoning_chain,
            "recommendation": recommendation,
            "confidence_score": min(0.95, 0.6 + len(risk_factors) * 0.05),
            "summary": f"Risk assessment completed with score {score}/100 ({level}). "
                       f"{len(risk_factors)} risk factors identified across "
                       f"{len(set(f['category'] for f in risk_factors))} categories. "
                       f"Recommendation: {recommendation}.",
        }
