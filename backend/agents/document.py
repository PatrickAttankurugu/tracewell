import logging
from datetime import datetime, timezone
from typing import Any

from backend.agents.base import BaseAgent
from backend.agents.context import for_prompt
from backend.agents.prompts import DOCUMENT_AGENT_PROMPT
from backend.services.tracing import tool

logger = logging.getLogger(__name__)


class DocumentAgent(BaseAgent):
    def __init__(self):
        super().__init__("DocumentAgent", DOCUMENT_AGENT_PROMPT)

    async def analyze(self, customer_data: dict, alert_data: dict) -> dict[str, Any]:
        """Analyze KYC documents for a customer."""
        kyc_data = customer_data.get("kyc_data", {})

        # The rule checks run first so the model reviews them with the record.
        local_checks = self._run_consistency_checks(customer_data, kyc_data)

        prompt = f"""Review this customer's KYC record. Today is {datetime.now(timezone.utc).date().isoformat()}.

CUSTOMER: {for_prompt({k: v for k, v in customer_data.items() if k != "kyc_data"})}

KYC RECORD (structured fields, no document images): {for_prompt(kyc_data)}

RULE CHECKS ALREADY RUN: {for_prompt({"checks": local_checks})}

ALERT: {for_prompt(alert_data)}

Check the fields against each other, note anything inconsistent, expired or missing, and say what a person should request."""

        findings = await self.query_llm_json(prompt)

        findings["local_consistency_checks"] = local_checks
        findings["agent"] = "document_analysis"
        findings["timestamp"] = datetime.now(timezone.utc).isoformat()

        return findings

    @tool(
        "kyc.consistency_checks",
        args=lambda customer_data, kyc_data: {"name": customer_data.get("name"), "kyc_fields": sorted((kyc_data or {}).keys())},
        result=lambda r: [f"{c['check']}:{c['status']}" for c in r],
    )
    def _run_consistency_checks(self, customer_data: dict, kyc_data: dict) -> list[dict]:
        """Run local data consistency checks."""
        checks = []

        # Check name consistency
        customer_name = customer_data.get("name", "").lower()
        doc_name = kyc_data.get("document_name", "").lower() if kyc_data else ""
        if doc_name and customer_name and doc_name != customer_name:
            checks.append({
                "check": "name_consistency",
                "status": "mismatch",
                "detail": f"Customer name '{customer_name}' differs from document name '{doc_name}'",
                "severity": "high",
            })
        elif customer_name:
            checks.append({
                "check": "name_consistency",
                "status": "pass",
                "detail": "Names match",
                "severity": "none",
            })

        # Check ID expiry
        id_expiry = kyc_data.get("id_expiry") if kyc_data else None
        if id_expiry:
            try:
                expiry_date = datetime.fromisoformat(str(id_expiry))
                # KYC systems usually store a plain date. A naive value compared with an
                # aware "now" raises TypeError, which used to be swallowed, so expired IDs
                # were never flagged. Treat naive values as UTC.
                if expiry_date.tzinfo is None:
                    expiry_date = expiry_date.replace(tzinfo=timezone.utc)
                if expiry_date < datetime.now(timezone.utc):
                    checks.append({
                        "check": "id_expiry",
                        "status": "expired",
                        "detail": f"ID expired on {id_expiry}",
                        "severity": "high",
                    })
            except (ValueError, TypeError):
                pass

        # Check for missing critical documents
        required_docs = ["id_document", "proof_of_address"]
        for doc in required_docs:
            if not kyc_data or doc not in kyc_data:
                checks.append({
                    "check": f"missing_{doc}",
                    "status": "missing",
                    "detail": f"Required document '{doc}' not provided",
                    "severity": "medium",
                })

        return checks
