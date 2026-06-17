"""Unit tests for the deterministic typology-detection engine.

These cover the rule-based core that runs regardless of LLM availability — the
part that must be correct and explainable for a compliance product. No DB or
network access required.
"""
from datetime import datetime, timezone, timedelta

import pytest

from backend.agents.network import NetworkAnalysisAgent
from backend.agents.risk_assessment import RiskAssessmentAgent


def _txn(amount, direction, days_ago=0, hours_ago=0, currency="NGN",
         counterparty="Acme Ltd", country="NG"):
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago, hours=hours_ago)
    return {
        "amount": amount,
        "currency": currency,
        "direction": direction,
        "transaction_type": "wire_transfer",
        "counterparty_name": counterparty,
        "counterparty_country": country,
        "transaction_date": dt.isoformat(),
    }


@pytest.fixture
def agent():
    # No GEMINI_API_KEY in the test env -> agent runs in deterministic mode.
    return NetworkAnalysisAgent()


def test_structuring_detected(agent):
    """Multiple deposits just under the NGN 5M threshold within the window."""
    txns = [_txn(4_500_000, "inbound", days_ago=d) for d in range(4)]
    result = agent._detect_structuring(txns)
    assert result["detected"] is True
    assert result["typology"] == "structuring"
    assert "FATF" in result["regulatory_reference"]


def test_structuring_not_triggered_by_normal_amounts(agent):
    """Small, well-below-threshold amounts should not look like structuring."""
    txns = [_txn(50_000, "inbound", days_ago=d) for d in range(4)]
    assert agent._detect_structuring(txns)["detected"] is False


def test_high_risk_jurisdiction_detected(agent):
    txns = [_txn(1_000_000, "outbound", country="KP", counterparty="Pyongyang Commerce")]
    result = agent._detect_high_risk_jurisdictions(txns)
    assert result["detected"] is True
    assert result["evidence"][0]["country"] == "KP"


def test_high_risk_jurisdiction_clean_for_domestic(agent):
    txns = [_txn(1_000_000, "outbound", country="NG")]
    assert agent._detect_high_risk_jurisdictions(txns)["detected"] is False


def test_round_tripping_detected(agent):
    """Funds sent to and received back from the same counterparty in similar amounts."""
    txns = [
        _txn(2_000_000, "outbound", days_ago=10, counterparty="Shell Co"),
        _txn(2_000_000, "inbound", days_ago=5, counterparty="Shell Co"),
    ]
    result = agent._detect_round_tripping(txns)
    assert result["detected"] is True


def test_network_stats_computed(agent):
    txns = [_txn(1_000_000, "inbound"), _txn(500_000, "outbound")]
    graph = agent._build_graph({"id": "c1", "name": "Test"}, txns)
    stats = agent._compute_network_stats(txns, graph)
    assert stats["total_transactions"] == 2
    assert stats["total_volume"] == 1_500_000
    assert stats["inbound_count"] == 1 and stats["outbound_count"] == 1


def test_rule_based_risk_assessment_sanctions_is_critical():
    """A sanctions hit must drive the score into the high/critical band."""
    ra = RiskAssessmentAgent()
    assessment = ra._rule_based_assessment(
        research_findings={"local_watchlist_check": {"sanctions_hits": [{"name": "X"}], "pep_hits": []}},
        document_findings={},
        regulatory_findings={},
        customer_data={"name": "X", "customer_type": "corporate"},
        alert_data={"priority": "high"},
        network_findings={},
    )
    assert assessment["risk_score"] >= 50
    assert assessment["risk_level"] in ("high", "critical")
    assert assessment["recommendation"] == "sar_required"
    assert any(f["category"] == "watchlist" for f in assessment["risk_factors"])


def test_rule_based_risk_assessment_clean_is_low():
    ra = RiskAssessmentAgent()
    assessment = ra._rule_based_assessment(
        research_findings={"local_watchlist_check": {"sanctions_hits": [], "pep_hits": []}},
        document_findings={"local_consistency_checks": []},
        regulatory_findings={"local_regulatory_check": {"due_diligence_level": "SDD"}},
        customer_data={"name": "Clean", "customer_type": "individual"},
        alert_data={"priority": "low"},
        network_findings={},
    )
    assert assessment["risk_score"] < 25
    assert assessment["risk_level"] == "low"
    assert assessment["recommendation"] == "auto_close"
