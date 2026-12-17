"""Agent evaluation runner.

Runs the real LangGraph investigation graph once per held-out case (no database, no
Redis), records a full trace per case, and scores:

* case pass rate: disposition acceptable AND required findings present AND no
  forbidden findings AND required tool calls made AND (for SARs) the draft names the
  subject and the typology
* disposition accuracy against the analyst's expected disposition
* tool-call correctness: share of required tool calls made with the right arguments
* fallback rate: share of LLM-backed agent steps that used the deterministic fallback
* tokens, cost (USD) and latency per investigation

Usage (from the repo root):
    python -m backend.eval.run --llm fallback   # deterministic path only, no model
    python -m backend.eval.run --llm scripted   # fake LLM, verifies the pipeline
    python -m backend.eval.run --llm anthropic --max-cost-usd 4   # Claude, needs ANTHROPIC_API_KEY
    python -m backend.eval.run --llm gemini     # real model, needs GEMINI_API_KEY
"""
from __future__ import annotations

import json
import statistics
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.agents.llm import LLMProvider, use_provider
from backend.services.tracing import start_trace

EVAL_DIR = Path(__file__).parent
CASES_PATH = EVAL_DIR / "cases.json"
RESULTS_DIR = EVAL_DIR / "results"

LLM_AGENT_STEPS = {
    "research", "document_analysis", "regulatory", "network_analysis",
    "risk_assessment", "sar_generation",
}
DECISION_TO_DISPOSITION = {"high": "sar", "critical": "sar", "medium": "escalate", "low": "auto_close"}
TYPOLOGY_CLASSES = [
    "structuring", "layering", "round_tripping", "rapid_movement",
    "velocity_anomaly", "high_risk_jurisdiction", "funnel_account",
]


# What each case set can and cannot claim. Shown beside every run of that set.
CASE_SET_NOTES = {
    "tracewell-heldout-v1": (
        "First case set (C01 to C16). It was used to find and fix defects, so every run "
        "on it is a development-set number."
    ),
    "tracewell-heldout-v2": (
        "Second case set (H01 to H14), written before the 17 Dec 2026 fixes. Only its "
        "first run (heldout-fallback-before-fixes) is a held-out number. The fixes were "
        "made with its failures in view, so later runs on it are development-set numbers."
    ),
}

# ---------------------------------------------------------------- case loading

def load_case_file(path: Path = CASES_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_state(case: dict, now: datetime | None = None) -> dict:
    """Turn a case definition into the graph's initial state. Dates in the case file
    are offsets from now, so detectors see the same relative timing on every run."""
    now = now or datetime.now(timezone.utc)
    c = case["customer"]
    kyc = dict(c.get("kyc", {}))
    expiry_days = kyc.pop("id_expiry_days_from_now", None)
    expiry_format = kyc.pop("id_expiry_format", "datetime")
    if expiry_days is not None:
        expiry = now + timedelta(days=expiry_days)
        kyc["id_expiry"] = expiry.date().isoformat() if expiry_format == "date" else expiry.isoformat()

    customer_data = {
        "id": f"case-{case['id']}",
        "name": c["name"],
        "customer_type": c.get("customer_type", "individual"),
        "jurisdiction": c.get("jurisdiction", "NG"),
        "risk_rating": c.get("risk_rating", "unrated"),
        "kyc_data": kyc,
    }
    a = case["alert"]
    alert_data = {
        "id": f"alert-{case['id']}",
        "type": a.get("type", "transaction_monitoring"),
        "source": "eval",
        "priority": a.get("priority", "medium"),
        "raw_data": {"description": a.get("description", "")},
    }
    transactions = []
    for i, t in enumerate(case.get("transactions", [])):
        when = now - timedelta(days=t.get("days_ago", 0), hours=t.get("hours_ago", 0))
        transactions.append({
            "id": f"{case['id']}-t{i + 1}",
            "amount": t["amount"],
            "currency": t.get("currency", "USD"),
            "direction": t["direction"],
            "transaction_type": t.get("transaction_type", "wire_transfer"),
            "counterparty_id": None,
            "counterparty_name": t.get("counterparty", ""),
            "counterparty_bank": t.get("bank", ""),
            "counterparty_country": t.get("country", ""),
            "reference": f"EVAL-{case['id']}-{i + 1}",
            "channel": t.get("channel", "online"),
            "status": "completed",
            "transaction_date": when.isoformat(),
        })
    return {
        "investigation_id": f"eval-{case['id']}",
        "alert_data": alert_data,
        "customer_data": customer_data,
        "transactions": transactions,
        "triage_result": None, "research_findings": None, "document_findings": None,
        "regulatory_findings": None, "network_findings": None, "risk_assessment": None,
        "risk_level": None, "risk_score": None, "sar_draft": None, "decision": None,
        "errors": [], "current_agent": None, "status_updates": [],
    }


# ---------------------------------------------------------------- scoring

def extract_findings(state: dict) -> set[str]:
    """Structured findings the agents produced, as comparable keys."""
    found: set[str] = set()
    research = state.get("research_findings") or {}
    watch = research.get("local_watchlist_check") or {}
    if watch.get("sanctions_hits"):
        found.add("sanctions_hit")
    if watch.get("pep_hits"):
        found.add("pep_hit")
    for t in (state.get("network_findings") or {}).get("typologies_detected", []):
        found.add(f"typology:{t.get('typology')}")
    for chk in (state.get("document_findings") or {}).get("local_consistency_checks", []):
        name, status = chk.get("check", ""), chk.get("status", "")
        if name == "name_consistency" and status == "mismatch":
            found.add("doc:name_mismatch")
        elif name == "id_expiry" and status == "expired":
            found.add("doc:id_expired")
        elif name.startswith("missing_"):
            found.add(f"doc:{name}")
    reg = (state.get("regulatory_findings") or {}).get("local_regulatory_check") or {}
    if reg.get("due_diligence_level"):
        found.add(f"dd:{reg['due_diligence_level']}")
    return found


def _fill(template: Any, case: dict) -> Any:
    if not isinstance(template, str):
        return template
    c = case["customer"]
    return (template.replace("{customer.name}", c["name"])
            .replace("{customer.jurisdiction}", c.get("jurisdiction", "")))


def check_tool_calls(required: list[dict], calls: list[dict], case: dict) -> list[dict]:
    """For each required call, was a call to that tool made with matching args?"""
    results = []
    for req in required:
        want_args = {k: _fill(v, case) for k, v in (req.get("args") or {}).items()}
        matched = False
        seen_args = []
        for call in calls:
            if call.get("tool") != req["tool"]:
                continue
            seen_args.append(call.get("args"))
            args = call.get("args") or {}
            if all(str(args.get(k, "")).lower() == str(v).lower() for k, v in want_args.items()):
                matched = True
                break
        results.append({
            "tool": req["tool"],
            "expected_args": want_args,
            "ok": matched,
            "detail": "called" if matched else ("called with other args" if seen_args else "not called"),
            "seen_args": seen_args[:3],
        })
    return results


def score_case(case: dict, common_tools: list[dict], state: dict, trace_dict: dict) -> dict:
    exp = case["expected"]
    disposition = DECISION_TO_DISPOSITION.get(state.get("decision") or "low", "auto_close")
    acceptable = exp.get("acceptable") or [exp["disposition"]]
    found = extract_findings(state)

    calls = [c for s in trace_dict["steps"] for c in s["tool_calls"]]
    tool_results = check_tool_calls(common_tools + case.get("required_tool_calls", []), calls, case)

    missing = [f for f in exp.get("required_findings", []) if f not in found]
    forbidden = [f for f in exp.get("forbidden_findings", []) if f in found]

    checks = [
        {"name": "disposition", "ok": disposition in acceptable,
         "detail": f"got {disposition}, acceptable {acceptable}"},
        {"name": "required_findings", "ok": not missing,
         "detail": "all present" if not missing else f"missing {missing}"},
        {"name": "forbidden_findings", "ok": not forbidden,
         "detail": "none present" if not forbidden else f"present {forbidden}"},
        {"name": "tool_calls", "ok": all(t["ok"] for t in tool_results),
         "detail": f"{sum(t['ok'] for t in tool_results)}/{len(tool_results)} required calls made"},
    ]
    sar_terms = exp.get("sar_must_mention") or []
    if exp["disposition"] == "sar" and disposition == "sar":
        sar = state.get("sar_draft") or {}
        text = json.dumps(sar, default=str).lower()
        absent = [t for t in sar_terms if t.lower() not in text]
        checks.append({"name": "sar_content", "ok": bool(sar) and not absent,
                       "detail": "draft names required terms" if sar and not absent
                       else ("no draft" if not sar else f"draft lacks {absent}")})

    # An LLM step is an agent step that attempted its LLM path (made a call or fell back).
    # The network agent skips the model when there are no transactions, and the SAR
    # agent only runs on SAR routes, so those are not counted.
    llm_steps = [s for s in trace_dict["steps"]
                 if s["name"] in LLM_AGENT_STEPS and (s["llm_calls"] or s["fallback"])]
    llm_calls = [c for s in trace_dict["steps"] for c in s["llm_calls"]]
    costs = [c.get("cost_usd") for c in llm_calls if c.get("cost_usd") is not None]

    return {
        "id": case["id"],
        "title": case["title"],
        "rationale": case.get("rationale", ""),
        "expected": {"disposition": exp["disposition"], "acceptable": acceptable,
                     "required_findings": exp.get("required_findings", []),
                     "forbidden_findings": exp.get("forbidden_findings", [])},
        "actual": {
            "disposition": disposition,
            "risk_score": state.get("risk_score"),
            "risk_level": state.get("risk_level"),
            "findings": sorted(found),
            "risk_factors": [f.get("factor") for f in (state.get("risk_assessment") or {}).get("risk_factors", [])],
            "sar_drafted": bool(state.get("sar_draft")),
            "sar_narrative": ((state.get("sar_draft") or {}).get("narrative") or "")[:1500],
        },
        "checks": checks,
        "tool_checks": tool_results,
        "passed": all(c["ok"] for c in checks),
        "disposition_exact": disposition == exp["disposition"],
        "metrics": {
            "latency_ms": trace_dict.get("total_ms"),
            "llm_calls": len(llm_calls),
            "llm_errors": sum(1 for c in llm_calls if c.get("outcome") != "ok"),
            "input_tokens": sum(c.get("input_tokens", 0) for c in llm_calls),
            "output_tokens": sum(c.get("output_tokens", 0) for c in llm_calls),
            "tokens_estimated": any(c.get("tokens_estimated") for c in llm_calls),
            "cost_usd": round(sum(costs), 6) if costs else 0.0,
            "llm_steps": len(llm_steps),
            "fallback_steps": sum(1 for s in llm_steps if s["fallback"]),
            "tool_calls": len(calls),
        },
        "trace": trace_dict,
    }


def compute_classification_metrics(samples: list[tuple[set[str], set[str]]],
                                   classes: list[str] = TYPOLOGY_CLASSES) -> dict:
    """Per-class precision/recall/F1 from (expected, predicted) label-set pairs."""
    per_class = {}
    for cls in classes:
        tp = sum(1 for e, p in samples if cls in e and cls in p)
        fp = sum(1 for e, p in samples if cls not in e and cls in p)
        fn = sum(1 for e, p in samples if cls in e and cls not in p)
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = (2 * precision * recall / (precision + recall)
              if precision and recall else (0.0 if precision is not None and recall is not None else None))
        per_class[cls] = {"tp": tp, "fp": fp, "fn": fn, "support": tp + fn,
                          "precision": None if precision is None else round(precision, 3),
                          "recall": None if recall is None else round(recall, 3),
                          "f1": None if f1 is None else round(f1, 3)}
    return per_class


def _pct(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def summarize_results(case_results: list[dict], case_file: dict) -> dict:
    n = len(case_results)
    tool_checks = [t for r in case_results for t in r["tool_checks"]]
    req_findings = sum(len(r["expected"]["required_findings"]) for r in case_results)
    hit_findings = sum(
        sum(1 for f in r["expected"]["required_findings"] if f in r["actual"]["findings"])
        for r in case_results
    )
    llm_steps = sum(r["metrics"]["llm_steps"] for r in case_results)
    fb_steps = sum(r["metrics"]["fallback_steps"] for r in case_results)
    latencies = [r["metrics"]["latency_ms"] for r in case_results if r["metrics"]["latency_ms"] is not None]
    costs = [r["metrics"]["cost_usd"] for r in case_results]
    in_tok = [r["metrics"]["input_tokens"] for r in case_results]
    out_tok = [r["metrics"]["output_tokens"] for r in case_results]

    # Typology detector quality on the held-out set: expected = required typology findings,
    # predicted = typologies the network agent reported.
    samples = []
    for r in case_results:
        exp = {f.split(":", 1)[1] for f in r["expected"]["required_findings"] if f.startswith("typology:")}
        pred = {f.split(":", 1)[1] for f in r["actual"]["findings"] if f.startswith("typology:")}
        samples.append((exp, pred))

    def p95(values):
        if not values:
            return None
        s = sorted(values)
        return round(s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))], 2)

    sar_cases = [r for r in case_results if r["expected"]["disposition"] == "sar"]
    non_sar = [r for r in case_results if r["expected"]["disposition"] != "sar"]
    return {
        "cases": n,
        "passed": sum(r["passed"] for r in case_results),
        "pass_rate": _pct(sum(r["passed"] for r in case_results), n),
        "disposition_acceptable_rate": _pct(sum(r["checks"][0]["ok"] for r in case_results), n),
        "disposition_exact_rate": _pct(sum(r["disposition_exact"] for r in case_results), n),
        "sar_recall": _pct(sum(1 for r in sar_cases if r["actual"]["disposition"] == "sar"), len(sar_cases)),
        "false_sar_rate": _pct(sum(1 for r in non_sar if r["actual"]["disposition"] == "sar"), len(non_sar)),
        "required_finding_recall": _pct(hit_findings, req_findings),
        "forbidden_finding_violations": sum(1 for r in case_results if not r["checks"][2]["ok"]),
        "tool_call_correctness": _pct(sum(t["ok"] for t in tool_checks), len(tool_checks)),
        "fallback_rate": _pct(fb_steps, llm_steps),
        "llm_calls_per_case": round(sum(r["metrics"]["llm_calls"] for r in case_results) / n, 2) if n else None,
        "llm_error_calls": sum(r["metrics"]["llm_errors"] for r in case_results),
        "mean_input_tokens": round(statistics.mean(in_tok), 1) if in_tok else None,
        "mean_output_tokens": round(statistics.mean(out_tok), 1) if out_tok else None,
        "tokens_estimated": any(r["metrics"]["tokens_estimated"] for r in case_results),
        "mean_cost_usd": round(statistics.mean(costs), 6) if costs else None,
        "total_cost_usd": round(sum(costs), 6),
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p50_latency_ms": round(statistics.median(latencies), 2) if latencies else None,
        "p95_latency_ms": p95(latencies),
        "typology_detection": compute_classification_metrics(samples),
    }


# ---------------------------------------------------------------- running

def _git_sha() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, cwd=EVAL_DIR, timeout=5).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


async def run_case(case: dict, common_tools: list[dict]) -> dict:
    from backend.graph.workflow import investigation_graph

    state = build_state(case)
    error = None
    with start_trace(run_id=f"eval-{case['id']}") as trace:
        try:
            final = await investigation_graph.ainvoke(state)
        except Exception as e:  # noqa: BLE001 - a crashed case is a failed case, not a crashed run
            final, error = state, f"{type(e).__name__}: {e}"
    result = score_case(case, common_tools, final, trace.to_dict())
    if error:
        result["passed"] = False
        result["checks"].append({"name": "graph_completed", "ok": False, "detail": error})
    return result


def _unpriced_calls(case_result: dict) -> int:
    """LLM calls that used tokens but have no price (unknown model id)."""
    calls = [c for step in case_result.get("trace", {}).get("steps", []) for c in step.get("llm_calls", [])]
    return sum(1 for c in calls
               if c.get("cost_usd") is None and (c.get("input_tokens") or c.get("output_tokens")))


async def run_eval(provider: LLMProvider | None, mode: str, case_ids: list[str] | None = None,
                   case_file: dict | None = None, max_cost_usd: float | None = None) -> dict:
    """Run the cases in order. With ``max_cost_usd``, stop before a case when the spend
    so far plus the costliest case so far would pass the budget, and stop at once if a
    call cannot be priced (the budget could not be enforced)."""
    case_file = case_file or load_case_file()
    cases = [c for c in case_file["cases"] if not case_ids or c["id"] in case_ids]
    common = case_file.get("common_required_tool_calls", [])
    started = datetime.now(timezone.utc)
    results = []
    stopped_early = None
    spent, costliest = 0.0, 0.0
    with use_provider(provider):
        for case in cases:
            if max_cost_usd is not None and spent + costliest > max_cost_usd:
                stopped_early = (f"budget: spent ${spent:.4f}, next case could cost about "
                                 f"${costliest:.4f}, budget ${max_cost_usd:.2f}; "
                                 f"{len(cases) - len(results)} case(s) not run")
                break
            result = await run_case(case, common)
            results.append(result)
            case_cost = result["metrics"]["cost_usd"] or 0.0
            spent += case_cost
            costliest = max(costliest, case_cost)
            if max_cost_usd is not None and _unpriced_calls(result):
                stopped_early = f"budget: case {case['id']} made LLM calls with no known price"
                break
    return {
        "run": {
            "mode": mode,
            "provider": getattr(provider, "name", None) or "none",
            "model": getattr(provider, "model", None),
            "case_set": case_file.get("name"),
            "case_set_note": CASE_SET_NOTES.get(case_file.get("name"), ""),
            "started_at": started.isoformat(),
            "git_sha": _git_sha(),
            "max_cost_usd": max_cost_usd,
            "stopped_early": stopped_early,
            "note": {
                "fallback": "No LLM. Every agent runs its deterministic path. These numbers measure the rule engines and the graph, not a model.",
                "scripted": "Fake LLM with canned responses (risk agent returns no score, so the rule scorer decides). Verifies tracing, token and cost accounting and fallback recording. Quality numbers here are not a model measurement; token counts are estimates (chars/4) and cost is priced as the named model.",
                "anthropic": "Real Claude calls through the Anthropic SDK. Token counts come from the API usage field (output includes thinking); cost uses Anthropic list prices for the model that served each call.",
                "gemini": "Real Gemini calls. Token counts come from the API usage metadata.",
            }.get(mode, ""),
        },
        "summary": summarize_results(results, case_file),
        "cases": results,
    }


def write_results(result: dict, name: str | None = None) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{name or result['run']['mode']}.json"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, default=str)
        f.write("\n")
    return path
