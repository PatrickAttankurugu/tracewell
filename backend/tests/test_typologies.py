"""Unit tests for the deterministic typology-detection engine.

These cover the rule-based core that runs regardless of LLM availability: the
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


# ---------------------------------------------------------------- 17 Dec 2026 detectors

def _t(amount, direction, counterparty, days_ago=0, hours_ago=0, currency="USD", country="GH",
       txn_type="wire_transfer"):
    t = _txn(amount, direction, days_ago=days_ago, hours_ago=hours_ago, currency=currency,
             counterparty=counterparty, country=country)
    t["transaction_type"] = txn_type
    return t


def test_structuring_needs_one_party_not_unrelated_payers(agent):
    """Three buyers each paying a dealer once is trade, not one party splitting."""
    buyers = [_t(8_500, "inbound", "Buyer A", 5), _t(9_400, "inbound", "Buyer B", 4), _t(9_100, "inbound", "Buyer C", 3)]
    assert agent._detect_structuring(buyers)["detected"] is False
    # The same three amounts from one counterparty are structuring.
    one_party = [_t(8_500, "inbound", "Same Co", 5), _t(9_400, "inbound", "Same Co", 4), _t(9_100, "inbound", "Same Co", 3)]
    assert agent._detect_structuring(one_party)["detected"] is True


def test_structuring_groups_cash_whatever_the_branch(agent):
    cash = [_t(9_800, "inbound", "Cash, branch 1", 2, txn_type="cash_deposit"),
            _t(9_400, "inbound", "Cash, branch 2", 2, txn_type="cash_deposit"),
            _t(9_650, "inbound", "Cash, branch 3", 1, txn_type="cash_deposit")]
    result = agent._detect_structuring(cash)
    assert result["detected"] is True and result["evidence"][0]["party"] == "cash"


def test_structuring_counts_identical_transactions(agent):
    """Three deposits with the same amount and timestamp used to collapse into one."""
    same = _t(9_500, "inbound", "Cash", 1, txn_type="cash_deposit")
    assert agent._detect_structuring([dict(same), dict(same), dict(same)])["detected"] is True


def test_structuring_skips_currencies_with_no_threshold(agent):
    """EUR 9,500 three times is not checked against the USD threshold."""
    eur = [_t(9_500, "inbound", "Same Co", d, currency="EUR") for d in range(3)]
    assert agent._detect_structuring(eur)["detected"] is False


def test_structuring_does_not_mix_directions(agent):
    mixed = [_t(9_500, "inbound", "Same Co", 2), _t(9_500, "outbound", "Same Co", 1), _t(9_500, "inbound", "Same Co", 0)]
    assert agent._detect_structuring(mixed)["detected"] is False


def test_layering_needs_matched_hops_not_many_countries(agent):
    """An exporter paid from four countries, paying local suppliers weeks later."""
    exporter = [
        _t(84_000, "inbound", "Buyer NL", 75, country="NL"), _t(61_000, "inbound", "Buyer DE", 52, country="DE"),
        _t(47_000, "inbound", "Buyer TR", 31, country="TR"), _t(58_000, "inbound", "Buyer MY", 9, country="MY"),
        _t(96_000, "outbound", "Farmers Coop", 64), _t(72_000, "outbound", "Farmers Coop", 22),
        _t(38_000, "outbound", "Payroll", 40), _t(29_000, "outbound", "Port Logistics", 15),
    ]
    assert agent._detect_layering(exporter, {})["detected"] is False


def test_layering_detected_on_pass_through_hops(agent):
    shell = [
        _t(240_000, "inbound", "Shell A", 9, country="EE"), _t(233_000, "outbound", "Shell B", 8, 6, country="HK"),
        _t(310_000, "inbound", "Shell C", 6, country="LB"), _t(301_000, "outbound", "Shell D", 5, 4, country="GB"),
    ]
    result = agent._detect_layering(shell, {})
    assert result["detected"] is True
    assert result["evidence"][0]["hops"] == 2 and len(result["evidence"][0]["countries_involved"]) == 4


def test_pass_through_ignores_money_returned_to_its_sender(agent):
    back = [_t(50_000, "inbound", "Same Co", 3), _t(49_000, "outbound", "Same Co", 2)]
    assert agent._detect_rapid_movement(back)["detected"] is False


def test_round_tripping_needs_similar_amounts_inside_the_window(agent):
    refund = [_t(14_000, "outbound", "Wholesaler", 20), _t(13_500, "outbound", "Wholesaler", 16),
              _t(2_900, "inbound", "Wholesaler", 11)]
    assert agent._detect_round_tripping(refund)["detected"] is False
    stale = [_t(250_000, "outbound", "Consultancy", 120), _t(245_000, "inbound", "Consultancy", 4)]
    assert agent._detect_round_tripping(stale)["detected"] is False
    loop = [_t(250_000, "outbound", "Consultancy", 14), _t(245_000, "inbound", "Consultancy", 4)]
    assert agent._detect_round_tripping(loop)["detected"] is True


def test_funnel_account_detected(agent):
    credits = [_t(2_000, "inbound", f"Sender {i}", 6 - i // 3, hours_ago=i) for i in range(12)]
    sweep = [_t(23_000, "outbound", "Parts Co", 1, country="CN")]
    result = agent._detect_funnel_account(credits + sweep)
    assert result["detected"] is True and result["evidence"][0]["senders"] == 12
    # The same credits swept to a party in the senders' own country are not a funnel.
    local = [_t(23_000, "outbound", "Local Wholesaler", 1, country="GH")]
    assert agent._detect_funnel_account(credits + local)["detected"] is False


def test_layering_hops_can_take_days_when_amounts_pass_on_whole(agent):
    slow = [
        _t(121_000, "inbound", "A", 14, country="CY"), _t(118_500, "inbound", "B", 13, country="PA"),
        _t(117_000, "outbound", "C", 8, country="SG"), _t(116_200, "outbound", "D", 7, country="HK"),
    ]
    assert agent._detect_layering(slow, {})["detected"] is True
    # The same timing with amounts that do not match is trade, not a hop.
    trade = [
        _t(121_000, "inbound", "A", 14, country="CY"), _t(118_500, "inbound", "B", 13, country="PA"),
        _t(80_000, "outbound", "C", 8, country="SG"), _t(60_000, "outbound", "D", 7, country="HK"),
    ]
    assert agent._detect_layering(trade, {})["detected"] is False


def test_funnel_account_not_triggered_by_a_shop(agent):
    """Twenty customer payments and a supplier payment for a fraction of them."""
    sales = [_t(400, "inbound", f"Customer {i}", 6 - i // 4, hours_ago=i) for i in range(20)]
    supplier = [_t(2_500, "outbound", "Supplier", 1)]
    assert agent._detect_funnel_account(sales + supplier)["detected"] is False
    # Few senders, even with a full sweep, is not a funnel.
    few = [_t(5_000, "inbound", f"Sender {i}", 3) for i in range(4)] + [_t(19_500, "outbound", "Co", 1)]
    assert agent._detect_funnel_account(few)["detected"] is False


def test_detectors_on_random_ordinary_activity(agent):
    """False positives on the demo seeder's random ordinary accounts (12 transactions
    among ten counterparties, random direction and amount). The original detectors
    labelled 99.95% of these as layering. This pins the rates so a looser rule shows up
    as a failing test, not as a quiet change in the demo."""
    import asyncio
    import collections
    import random
    import uuid

    from backend import seed

    random.seed(20261217)
    n = 400
    seen = collections.Counter()
    flagged = 0
    for _ in range(n):
        txns = [{
            "amount": t.amount, "currency": t.currency, "direction": t.direction,
            "transaction_type": t.transaction_type, "counterparty_name": t.counterparty_name,
            "counterparty_country": t.counterparty_country,
            "transaction_date": t.transaction_date.isoformat(),
        } for t in seed._generate_normal_transactions(uuid.uuid4())]
        found = asyncio.run(agent.analyze({"id": "c", "name": "N"}, {"priority": "low"}, txns))
        names = [t["typology"] for t in found["typologies_detected"]]
        flagged += bool(names)
        seen.update(names)
    assert seen["layering"] / n < 0.02
    assert seen["structuring"] == 0 and seen["funnel_account"] == 0
    assert flagged / n < 0.12


def test_rule_score_explanation_matches_the_arithmetic():
    """The points printed for each typology are the points added to the score."""
    import asyncio

    net = asyncio.run(NetworkAnalysisAgent().analyze(
        {"id": "c", "name": "N"}, {"priority": "low"},
        [_t(9_500, "inbound", "Cash", d, txn_type="cash_deposit") for d in range(3)],
    ))
    assessment = RiskAssessmentAgent()._rule_based_assessment(
        research_findings={"local_watchlist_check": {"sanctions_hits": [], "pep_hits": []}},
        document_findings={"local_consistency_checks": []},
        regulatory_findings={"local_regulatory_check": {"due_diligence_level": "SDD"}},
        customer_data={"name": "N"}, alert_data={"priority": "low"}, network_findings=net,
    )
    assert assessment["risk_score"] == sum(f["weight"] for f in assessment["risk_factors"])
    assert "confidence_score" not in assessment and "confidence_score" not in net