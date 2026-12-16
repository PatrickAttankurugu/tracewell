"""Disposition policy: shared score bands and hard-finding floors."""
from backend.graph.policy import band, decide


def _state(score=0, sanctions=None, pep=None, txns=None, checks=None, name="Subject"):
    return {
        "risk_score": score,
        "customer_data": {"name": name},
        "research_findings": {"local_watchlist_check": {"sanctions_hits": sanctions or [], "pep_hits": pep or []}},
        "transactions": txns or [],
        "document_findings": {"local_consistency_checks": checks or []},
    }


def test_bands_match_risk_scorer():
    assert band(0) == "low" and band(24) == "low"
    assert band(25) == "medium" and band(49) == "medium"
    assert band(50) == "high" and band(100) == "high"
    assert band(None) == "low"


def test_exact_sanctions_match_forces_sar():
    hit = [{"name": "Ardent Meridian Shipping LLC", "match_type": "primary_name"}]
    decision, why = decide(_state(10, sanctions=hit, name="Ardent Meridian Shipping LLC"))
    assert decision == "high" and why["policy_floor"] == "high"


def test_fuzzy_sanctions_hit_escalates_only():
    hit = [{"name": "Tessaro Vane", "match_type": "primary_name"}]
    decision, _ = decide(_state(0, sanctions=hit, name="Tessa Vane"))
    assert decision == "medium"


def test_pep_never_auto_closes():
    assert decide(_state(5, pep=[{"name": "x"}]))[0] == "medium"


def test_comprehensively_sanctioned_jurisdiction_forces_sar():
    assert decide(_state(20, txns=[{"counterparty_country": "kp"}]))[0] == "high"
    assert decide(_state(20, txns=[{"counterparty_country": "TZ"}]))[0] == "low"


def test_high_severity_kyc_failure_escalates():
    assert decide(_state(0, checks=[{"severity": "high"}]))[0] == "medium"
    assert decide(_state(0, checks=[{"severity": "medium"}]))[0] == "low"


def test_floor_never_lowers_a_high_score():
    assert decide(_state(80, pep=[{"name": "x"}]))[0] == "high"
