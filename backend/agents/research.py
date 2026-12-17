import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.context import for_prompt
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
        prompt = f"""Interpret the watchlist search results for this customer.

CUSTOMER: {for_prompt(customer_data)}

ALERT: {for_prompt(alert_data)}

WATCHLIST SEARCH RESULTS (sanctions and PEP lists, searched by name):
{for_prompt(local_findings)}

Assess each hit, list the risk indicators the data supports, and list what was not checked."""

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
