"""What an agent's findings look like inside another agent's prompt.

Findings carry fields that exist for the UI or the audit trail: the full transaction
graph, every regulation that was looked up, timestamps. Pasting them into the risk and
SAR prompts cost tokens and added nothing the model could use, so prompts get a compact
view built here. The stored findings are unchanged.
"""
from __future__ import annotations

import json

# Keys dropped from findings before they go into a prompt.
_PROMPT_NOISE = {"graph", "applicable_regulations_source", "timestamp", "checked_at", "agent"}

MAX_PROMPT_TRANSACTIONS = 60


def for_prompt(findings: dict | None) -> str:
    """Compact JSON of findings without the fields a model cannot use."""
    def strip(value):
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k not in _PROMPT_NOISE}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value

    return json.dumps(strip(findings or {}), default=str, separators=(",", ":"))


def transaction_rows(transactions: list[dict] | None, limit: int = MAX_PROMPT_TRANSACTIONS) -> list[dict]:
    """Transactions as short rows, oldest first."""
    ordered = sorted(transactions or [], key=lambda t: t.get("transaction_date", ""))
    return [
        {
            "date": (t.get("transaction_date") or "")[:16],
            "direction": t.get("direction"),
            "amount": t.get("amount"),
            "currency": t.get("currency"),
            "type": t.get("transaction_type"),
            "counterparty": t.get("counterparty_name"),
            "country": t.get("counterparty_country"),
        }
        for t in ordered[:limit]
    ]
