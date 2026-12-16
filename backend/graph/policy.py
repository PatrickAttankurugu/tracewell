"""Disposition policy: one place that turns a risk score and hard findings into a route.

Two layers:

1. Score bands, shared with the rule-based risk scorer so its recommendation and the
   graph's route can never disagree (they did before: the scorer recommended a SAR at
   50 while the decision node only routed to a SAR at 75).
2. Policy floors. Some findings set a minimum outcome whatever the score, because AML
   practice does not leave them to a weighted sum:
   * an exact sanctions-list name match, or any payment to a comprehensively
     sanctioned jurisdiction, goes to a SAR draft;
   * any other sanctions name hit, any PEP hit (FATF Recommendation 12) and any
     high-severity KYC document failure go at least to a human.
"""
from __future__ import annotations

SAR_THRESHOLD = 50
ESCALATE_THRESHOLD = 25

# Jurisdictions under comprehensive (country-wide) sanctions programmes. Payments to
# these are prohibited outright, not merely higher risk.
COMPREHENSIVELY_SANCTIONED = {"KP", "IR", "SY", "CU"}

_RANK = {"low": 0, "medium": 1, "high": 2}


def band(score: float | int | None) -> str:
    score = score or 0
    if score >= SAR_THRESHOLD:
        return "high"
    if score >= ESCALATE_THRESHOLD:
        return "medium"
    return "low"


def policy_floor(state: dict) -> tuple[str, list[str]]:
    """Minimum decision implied by hard findings, with the reasons."""
    floor, reasons = "low", []

    def raise_to(level: str, reason: str):
        nonlocal floor
        reasons.append(reason)
        if _RANK[level] > _RANK[floor]:
            floor = level

    research = state.get("research_findings") or {}
    watch = research.get("local_watchlist_check") or {}
    sanctions = watch.get("sanctions_hits") or []
    customer_name = (state.get("customer_data") or {}).get("name", "").strip().lower()
    exact = [h for h in sanctions
             if h.get("match_type") == "primary_name" and h.get("name", "").strip().lower() == customer_name]
    if exact:
        raise_to("high", "Exact sanctions-list name match")
    elif sanctions:
        raise_to("medium", "Possible sanctions name match needs human clearance")

    if watch.get("pep_hits"):
        raise_to("medium", "PEP or PEP associate: enhanced due diligence (FATF R12)")

    for txn in state.get("transactions") or []:
        country = (txn.get("counterparty_country") or "").upper()
        if country in COMPREHENSIVELY_SANCTIONED:
            raise_to("high", f"Payment involving comprehensively sanctioned jurisdiction {country}")
            break

    checks = (state.get("document_findings") or {}).get("local_consistency_checks") or []
    if any(c.get("severity") == "high" for c in checks):
        raise_to("medium", "High-severity KYC document failure")

    return floor, reasons


def decide(state: dict) -> tuple[str, dict]:
    """Final decision (low / medium / high) and an explanation of how it was reached."""
    score_band = band(state.get("risk_score"))
    floor, reasons = policy_floor(state)
    decision = floor if _RANK[floor] > _RANK[score_band] else score_band
    return decision, {
        "score_band": score_band,
        "policy_floor": floor,
        "floor_reasons": reasons,
        "thresholds": {"sar": SAR_THRESHOLD, "escalate": ESCALATE_THRESHOLD},
    }
