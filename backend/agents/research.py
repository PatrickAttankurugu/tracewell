import json
import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.prompts import RESEARCH_AGENT_PROMPT

logger = logging.getLogger(__name__)


class ResearchAgent(BaseAgent):
    def __init__(self):
        super().__init__("ResearchAgent", RESEARCH_AGENT_PROMPT)

    async def investigate(self, customer_data: dict, alert_data: dict) -> dict[str, Any]:
        """Perform research investigation on a customer."""
        # Check against local watchlists first
        local_findings = await self._check_local_watchlists(customer_data)

        # Build LLM prompt with context
        prompt = f"""Analyze the following customer and alert for potential compliance risks:

CUSTOMER DATA:
{json.dumps(customer_data, indent=2, default=str)}

ALERT DATA:
{json.dumps(alert_data, indent=2, default=str)}

LOCAL WATCHLIST FINDINGS:
{json.dumps(local_findings, indent=2, default=str)}

Based on the available information, perform a thorough risk research analysis.
Consider sanctions lists, PEP databases, adverse media, and corporate links.
Provide your findings as structured JSON."""

        findings = await self.query_llm_json(prompt)

        # Merge local findings with LLM analysis
        findings["local_watchlist_check"] = local_findings
        findings["agent"] = "research"
        findings["timestamp"] = datetime.now(timezone.utc).isoformat()

        return findings

    async def _check_local_watchlists(self, customer_data: dict) -> dict:
        """Check customer against local watchlist data."""
        from backend.services.knowledge_base import KnowledgeBase

        kb = KnowledgeBase()
        name = customer_data.get("name", "")
        jurisdiction = customer_data.get("jurisdiction", "")

        sanctions_hits = kb.search_sanctions(name)
        pep_hits = kb.search_pep(name, jurisdiction)

        return {
            "sanctions_hits": sanctions_hits,
            "pep_hits": pep_hits,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
