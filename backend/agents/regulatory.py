import json
import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.context import for_prompt
from backend.agents.prompts import REGULATORY_AGENT_PROMPT
from backend.services.tracing import tool

logger = logging.getLogger(__name__)


class RegulatoryAgent(BaseAgent):
    def __init__(self):
        super().__init__("RegulatoryAgent", REGULATORY_AGENT_PROMPT)

    async def check_compliance(self, customer_data: dict, alert_data: dict) -> dict[str, Any]:
        """Check regulatory compliance for the investigation."""
        # Get relevant regulations from knowledge base
        from backend.services.knowledge_base import KnowledgeBase

        kb = KnowledgeBase()
        jurisdiction = customer_data.get("jurisdiction", "NG")
        alert_type = alert_data.get("type", "transaction_monitoring")

        relevant_regs = kb.get_regulations(jurisdiction, alert_type)
        reporting_thresholds = kb.get_reporting_thresholds(jurisdiction)

        # The rule check runs first so the model sees the level the rules assigned.
        local_check = self._determine_due_diligence(customer_data, alert_data)

        prompt = f"""Say which of these regulations apply to this customer and alert.

CUSTOMER: {for_prompt({k: v for k, v in customer_data.items() if k != "kyc_data"})}

ALERT: {for_prompt(alert_data)}

REGULATIONS RETURNED BY THE LOOKUP FOR JURISDICTION {jurisdiction}:
{json.dumps(relevant_regs, default=str, separators=(",", ":"))}

REPORTING THRESHOLDS:
{json.dumps(reporting_thresholds, default=str, separators=(",", ":"))}

DUE DILIGENCE LEVEL ASSIGNED BY THE RULES: {for_prompt(local_check)}

State the due diligence level, the reporting obligations with their thresholds, and any compliance gaps."""

        findings = await self.query_llm_json(prompt)

        findings["local_regulatory_check"] = local_check
        findings["applicable_regulations_source"] = relevant_regs
        findings["agent"] = "regulatory"
        findings["timestamp"] = datetime.now(timezone.utc).isoformat()

        return findings

    @tool(
        "rules.due_diligence_level",
        args=lambda customer_data, alert_data: {
            "customer_type": customer_data.get("customer_type"),
            "risk_rating": customer_data.get("risk_rating"),
            "priority": alert_data.get("priority"),
        },
        result=lambda r: {"level": r.get("due_diligence_level"), "triggers": r.get("edd_triggers")},
    )
    def _determine_due_diligence(self, customer_data: dict, alert_data: dict) -> dict:
        """Determine required due diligence level based on rules."""
        customer_type = customer_data.get("customer_type", "individual")
        risk_rating = customer_data.get("risk_rating", "unrated")
        alert_priority = alert_data.get("priority", "medium")

        # EDD triggers
        edd_triggers = []
        if customer_type == "corporate":
            edd_triggers.append("Corporate customer requires enhanced scrutiny")
        if risk_rating == "high":
            edd_triggers.append("Customer has existing high risk rating")
        if alert_priority in ("high", "critical"):
            edd_triggers.append("High priority alert")

        # FATF Recommendation 12: a PEP (or close associate) requires EDD on its own.
        from backend.services.knowledge_base import KnowledgeBase

        pep_hits = KnowledgeBase().search_pep(
            customer_data.get("name", ""), customer_data.get("jurisdiction", "")
        )
        if pep_hits:
            edd_triggers.append("PEP or PEP associate (FATF Recommendation 12)")

        # Determine level
        if pep_hits or len(edd_triggers) >= 2:
            level = "EDD"
        elif len(edd_triggers) == 1 or risk_rating == "medium":
            level = "CDD"
        else:
            level = "SDD"

        return {
            "due_diligence_level": level,
            "edd_triggers": edd_triggers,
            "customer_type": customer_type,
            "risk_rating": risk_rating,
        }
