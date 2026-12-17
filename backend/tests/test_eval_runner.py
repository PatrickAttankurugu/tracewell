"""Tests for the agent eval: case file integrity, scoring helpers, and full graph runs
with no model, with the scripted fake LLM, and with injected LLM failures."""
import asyncio
import json
import re
from datetime import date, datetime, timezone

from backend.agents.llm import ScriptedProvider
from backend.eval.runner import (
    build_state, check_tool_calls, compute_classification_metrics, extract_findings,
    load_case_file, run_eval,
)

CASES = load_case_file()
DISPOSITIONS = {"auto_close", "escalate", "sar"}
FINDING = re.compile(r"^(sanctions_hit|pep_hit|typology:\w+|doc:\w+|dd:(SDD|CDD|EDD))$")
ALL_NODES = {"triage", "research", "document_analysis", "regulatory", "network_analysis",
             "risk_assessment", "decision"}


def _run(provider, mode, ids):
    return asyncio.run(run_eval(provider, mode, ids))


def _step(case_result, name):
    return next(s for s in case_result["trace"]["steps"] if s["name"] == name)


# ---------------------------------------------------------------- case file

def test_case_ids_unique_and_well_formed():
    ids = [c["id"] for c in CASES["cases"]]
    assert len(ids) == len(set(ids)) >= 12
    assert CASES["synthetic"] is True


def test_expected_outcomes_are_valid():
    for c in CASES["cases"]:
        exp = c["expected"]
        assert exp["disposition"] in DISPOSITIONS, c["id"]
        acceptable = exp.get("acceptable") or [exp["disposition"]]
        assert exp["disposition"] in acceptable, c["id"]
        assert set(acceptable) <= DISPOSITIONS, c["id"]
        for f in exp.get("required_findings", []) + exp.get("forbidden_findings", []):
            assert FINDING.match(f), (c["id"], f)
        assert not set(exp.get("required_findings", [])) & set(exp.get("forbidden_findings", [])), c["id"]
        if exp["disposition"] == "sar":
            assert exp.get("sar_must_mention"), c["id"]


def test_case_set_covers_every_disposition():
    seen = {c["expected"]["disposition"] for c in CASES["cases"]}
    assert seen == DISPOSITIONS


# ---------------------------------------------------------------- helpers

def test_build_state_resolves_relative_dates():
    case = next(c for c in CASES["cases"] if c["id"] == "C13")
    now = datetime(2027, 1, 10, tzinfo=timezone.utc)
    state = build_state(case, now=now)
    assert state["customer_data"]["kyc_data"]["id_expiry"] == date(2026, 6, 24).isoformat()
    assert all(t["transaction_date"] < now.isoformat() for t in state["transactions"])
    assert state["customer_data"]["name"] == "Kwabena Asante-Mills"


def test_extract_findings_maps_agent_outputs():
    state = {
        "research_findings": {"local_watchlist_check": {"sanctions_hits": [{"name": "x"}], "pep_hits": []}},
        "network_findings": {"typologies_detected": [{"typology": "structuring"}]},
        "document_findings": {"local_consistency_checks": [
            {"check": "name_consistency", "status": "mismatch"},
            {"check": "id_expiry", "status": "expired"},
            {"check": "missing_proof_of_address", "status": "missing"},
        ]},
        "regulatory_findings": {"local_regulatory_check": {"due_diligence_level": "EDD"}},
    }
    assert extract_findings(state) == {
        "sanctions_hit", "typology:structuring", "doc:name_mismatch", "doc:id_expired",
        "doc:missing_proof_of_address", "dd:EDD",
    }


def test_check_tool_calls_matches_args_and_placeholders():
    case = {"customer": {"name": "Ama Boateng", "jurisdiction": "GH"}}
    required = [
        {"tool": "watchlist.search_sanctions", "args": {"name": "{customer.name}"}},
        {"tool": "regulations.lookup", "args": {"jurisdiction": "{customer.jurisdiction}"}},
        {"tool": "graph.build"},
    ]
    calls = [
        {"tool": "watchlist.search_sanctions", "args": {"name": "ama boateng"}},
        {"tool": "regulations.lookup", "args": {"jurisdiction": "NG"}},
    ]
    res = check_tool_calls(required, calls, case)
    assert [r["ok"] for r in res] == [True, False, False]
    assert res[1]["detail"] == "called with other args"
    assert res[2]["detail"] == "not called"


def test_classification_metrics():
    m = compute_classification_metrics([({"structuring"}, {"structuring", "layering"}), (set(), set())])
    assert m["structuring"]["precision"] == 1.0 and m["structuring"]["recall"] == 1.0
    assert m["layering"]["fp"] == 1 and m["layering"]["precision"] == 0.0
    assert m["layering"]["recall"] is None  # no positives: recall undefined, not zero


# ---------------------------------------------------------------- full runs

def test_deterministic_run_traces_every_step_and_tool():
    result = _run(None, "fallback", ["C01", "C04", "C13"])
    assert result["summary"]["cases"] == 3
    for case in result["cases"]:
        names = {s["name"] for s in case["trace"]["steps"]}
        assert ALL_NODES <= names
        assert all(s["latency_ms"] is not None and s["error"] is None for s in case["trace"]["steps"])
        tools = {t["tool"] for s in case["trace"]["steps"] for t in s["tool_calls"]}
        assert {"watchlist.search_sanctions", "watchlist.search_pep", "regulations.lookup",
                "kyc.consistency_checks", "rules.due_diligence_level", "rules.risk_scoring"} <= tools
        assert case["metrics"]["llm_calls"] == 0 and case["metrics"]["cost_usd"] == 0.0
    assert result["summary"]["fallback_rate"] == 1.0


def test_deterministic_run_known_outcomes():
    result = _run(None, "fallback", ["C04", "C13"])
    by_id = {c["id"]: c for c in result["cases"]}
    assert by_id["C04"]["actual"]["disposition"] == "sar"
    assert "template.sar_draft" in {t["tool"] for t in _step(by_id["C04"], "sar_generation")["tool_calls"]}
    assert "doc:id_expired" in by_id["C13"]["actual"]["findings"]


def test_scripted_llm_records_tokens_cost_and_risk_fallback():
    provider = ScriptedProvider()
    result = _run(provider, "scripted", ["C02"])
    case = result["cases"][0]
    calls = [c for s in case["trace"]["steps"] for c in s["llm_calls"]]
    agents = {c["agent"] for c in calls}
    assert {"ResearchAgent", "DocumentAgent", "RegulatoryAgent", "NetworkAnalysisAgent",
            "RiskAssessmentAgent"} <= agents
    assert all(c["outcome"] == "ok" and c["input_tokens"] > 0 and c["cost_usd"] > 0 for c in calls)
    assert case["metrics"]["tokens_estimated"] is True
    risk = _step(case, "risk_assessment")
    assert risk["fallback"] and risk["fallback_reasons"] == ["llm_output_missing_fields"]
    assert not _step(case, "research")["fallback"]


def test_llm_score_drives_disposition_when_valid():
    # A valid model score is used as-is: 30 on a clean case sends it to a human.
    provider = ScriptedProvider(responses={
        "RiskAssessmentAgent": json.dumps({"risk_score": 30, "risk_level": "medium", "risk_factors": []}),
    })
    case = _run(provider, "scripted", ["C01"])["cases"][0]
    assert case["actual"]["disposition"] == "escalate"
    assert case["actual"]["risk_score"] == 30
    assert not _step(case, "risk_assessment")["fallback"]


def test_model_score_alone_cannot_draft_a_sar():
    # 90 on a clean case: no typology, no sanctions hit, so nothing a SAR could rest on.
    provider = ScriptedProvider(responses={
        "RiskAssessmentAgent": json.dumps({"risk_score": 90, "risk_level": "critical", "risk_factors": []}),
    })
    case = _run(provider, "scripted", ["C01"])["cases"][0]
    assert case["actual"]["disposition"] == "escalate"
    assert not case["actual"]["sar_drafted"]


def test_detected_typology_drafts_a_sar_whatever_the_model_scores():
    # The model scores a structuring case at 5. The typology floor still drafts a SAR.
    provider = ScriptedProvider(responses={
        "RiskAssessmentAgent": json.dumps({"risk_score": 5, "risk_level": "low", "risk_factors": []}),
        "SARAgent": json.dumps({"narrative": "Structuring draft."}),
    })
    case = _run(provider, "scripted", ["C02"])["cases"][0]
    assert "typology:structuring" in case["actual"]["findings"]
    assert case["actual"]["disposition"] == "sar"
    assert not _step(case, "sar_generation")["fallback"]


def test_out_of_range_llm_score_falls_back_to_rules():
    provider = ScriptedProvider(responses={"RiskAssessmentAgent": json.dumps({"risk_score": 420})})
    case = _run(provider, "scripted", ["C01"])["cases"][0]
    assert _step(case, "risk_assessment")["fallback"]
    assert case["actual"]["disposition"] == "auto_close"


def test_llm_error_and_parse_error_fall_back():
    provider = ScriptedProvider(fail_agents={"ResearchAgent"}, responses={"DocumentAgent": "not json"})
    case = _run(provider, "scripted", ["C13"])["cases"][0]
    research, document = _step(case, "research"), _step(case, "document_analysis")
    assert research["fallback_reasons"] == ["llm_error"]
    assert research["llm_calls"][0]["outcome"] == "error"
    assert document["fallback_reasons"] == ["llm_parse_error"]
    # Deterministic findings survive the LLM failures.
    assert "doc:name_mismatch" in case["actual"]["findings"]
    assert case["metrics"]["llm_errors"] == 2


def test_budget_stops_a_paid_run_before_the_next_case():
    import asyncio

    from backend.agents.llm import ScriptedProvider
    from backend.eval.runner import run_eval

    # Scripted calls are priced (estimated tokens), so a tiny budget stops after case one.
    result = asyncio.run(run_eval(ScriptedProvider(), "scripted", ["C01", "C02", "C03"], max_cost_usd=0.000001))
    assert len(result["cases"]) == 1
    assert result["run"]["stopped_early"].startswith("budget")
    full = asyncio.run(run_eval(ScriptedProvider(), "scripted", ["C01", "C02"], max_cost_usd=100))
    assert len(full["cases"]) == 2 and full["run"]["stopped_early"] is None


def test_template_sar_cites_transactions_and_typology():
    """The rule-path SAR used to see only the risk score. It now names the typology and
    lists the transactions, so a reader can see what happened and for how much."""
    case = _run(None, "fallback", ["C12"])["cases"][0]
    narrative = case["actual"]["sar_narrative"]
    assert case["actual"]["sar_drafted"]
    assert "Transactions reviewed" in narrative and "(KP)" in narrative
    assert "high_risk_jurisdiction" in narrative


def test_prompts_carry_transactions_not_the_graph_dump():
    from backend.agents.context import for_prompt, transaction_rows

    findings = {"graph": {"nodes": [1, 2]}, "applicable_regulations_source": ["x"], "kept": {"timestamp": "t", "a": 1}}
    assert for_prompt(findings) == '{"kept":{"a":1}}'
    rows = transaction_rows([{"transaction_date": "2026-12-02T10:00:00+00:00", "amount": 5, "direction": "inbound",
                              "currency": "USD", "counterparty_name": "B"},
                             {"transaction_date": "2026-12-01T10:00:00+00:00", "amount": 9, "direction": "outbound",
                              "currency": "USD", "counterparty_name": "A"}])
    assert [r["counterparty"] for r in rows] == ["A", "B"] and rows[0]["date"] == "2026-12-01T10:00"