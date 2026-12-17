"""Disposition policy: shared score bands and hard-finding floors."""
from backend.graph.policy import band, decide


def _state(score=0, sanctions=None, pep=None, txns=None, checks=None, name="Subject", typologies=None):
    return {
        "risk_score": score,
        "customer_data": {"name": name},
        "research_findings": {"local_watchlist_check": {"sanctions_hits": sanctions or [], "pep_hits": pep or []}},
        "transactions": txns or [],
        "document_findings": {"local_consistency_checks": checks or []},
        "network_findings": {"typologies_detected": typologies or []},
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


def test_floor_never_lowers_a_score_band():
    # A floor is a minimum. A typology with a high score stays a SAR draft.
    decision, why = decide(_state(80, pep=[{"name": "x"}], typologies=[{"typology": "structuring"}]))
    assert decision == "high" and not why["capped_for_no_sar_basis"]


def test_high_score_without_a_sar_basis_goes_to_a_human():
    # A PEP with ordinary activity that the model scores at 80: enhanced due diligence
    # by a person, not a SAR. This is the failure the first Claude run showed twice.
    decision, why = decide(_state(80, pep=[{"name": "x"}]))
    assert decision == "medium"
    assert why["capped_for_no_sar_basis"] and why["sar_basis"] == []
    # The same score with no findings at all is also capped.
    assert decide(_state(95))[0] == "medium"


def test_sanctions_hit_is_a_sar_basis():
    hit = [{"name": "Tessaro Vane", "match_type": "alias"}]
    decision, why = decide(_state(60, sanctions=hit, name="T. Vane"))
    assert decision == "high" and why["sar_basis"] == ["sanctions_hit"]


def test_reportable_typology_sets_a_sar_floor():
    for name in ("structuring", "layering", "round_tripping", "funnel_account"):
        decision, why = decide(_state(10, typologies=[{"typology": name}]))
        assert decision == "high", name
        assert f"Detected typology: {name}" in why["floor_reasons"]


def test_risk_indicators_do_not_set_a_floor():
    # Velocity and listed-jurisdiction exposure raise the score; they are not a floor.
    assert decide(_state(10, typologies=[{"typology": "velocity_anomaly"}]))[0] == "low"
    assert decide(_state(10, typologies=[{"typology": "high_risk_jurisdiction"}]))[0] == "low"
    # They are still a basis, so a high score with one of them can draft a SAR.
    assert decide(_state(60, typologies=[{"typology": "high_risk_jurisdiction"}]))[0] == "high"


def test_one_pass_through_pair_escalates_by_score_two_set_a_floor():
    one = [{"typology": "rapid_movement", "evidence": [{}]}]
    two = [{"typology": "rapid_movement", "evidence": [{}, {}]}]
    assert decide(_state(10, typologies=one))[0] == "low"
    assert decide(_state(10, typologies=two))[0] == "high"
