"""Command line entry point for the agent eval. See backend/eval/runner.py.

    python -m backend.eval.run --llm fallback
    python -m backend.eval.run --llm scripted
    ANTHROPIC_API_KEY=... python -m backend.eval.run --llm anthropic --max-cost-usd 4
    GEMINI_API_KEY=... python -m backend.eval.run --llm gemini
"""
import argparse
import asyncio
import logging
import sys

from backend.agents.llm import AnthropicProvider, GeminiProvider, ScriptedProvider
from backend.config import settings
from backend.eval.runner import EVAL_DIR, load_case_file, run_eval, write_results


def _fmt(v, pct=False):
    if v is None:
        return "n/a"
    return f"{v * 100:.1f}%" if pct else str(v)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run the Tracewell agent eval")
    parser.add_argument("--llm", choices=["fallback", "scripted", "anthropic", "gemini"], default="fallback")
    parser.add_argument("--model", default=None,
                        help="Model id (default: ANTHROPIC_MODEL or GEMINI_MODEL for the chosen mode)")
    parser.add_argument("--effort", default=None, help="anthropic mode: output_config.effort (default: ANTHROPIC_EFFORT)")
    parser.add_argument("--max-cost-usd", type=float, default=None,
                        help="Stop before the next case if spend so far plus the costliest case so far would pass this")
    parser.add_argument("--cases", default=None, help="Comma-separated case ids, e.g. C01,C04")
    parser.add_argument("--case-set", default="cases", choices=["cases", "heldout"],
                        help="cases: the development set (default). heldout: the second set, backend/eval/heldout.json")
    parser.add_argument("--out", default=None, help="Result file name without .json (default: the mode)")
    parser.add_argument("--fail-agents", default="", help="scripted mode: agents to fail, e.g. RiskAssessmentAgent")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)

    if args.llm == "anthropic":
        if not settings.ANTHROPIC_API_KEY:
            print("ANTHROPIC_API_KEY is not set. Not running the real-model eval.", file=sys.stderr)
            return 2
        provider = AnthropicProvider(settings.ANTHROPIC_API_KEY, args.model or settings.ANTHROPIC_MODEL,
                                     effort=args.effort)
    elif args.llm == "gemini":
        if not settings.GEMINI_API_KEY:
            print("GEMINI_API_KEY is not set. Not running the real-model eval.", file=sys.stderr)
            return 2
        provider = GeminiProvider(settings.GEMINI_API_KEY, args.model or settings.GEMINI_MODEL)
    elif args.llm == "scripted":
        fail = {a.strip() for a in args.fail_agents.split(",") if a.strip()}
        provider = ScriptedProvider(fail_agents=fail)
    else:
        provider = None

    case_ids = [c.strip() for c in args.cases.split(",")] if args.cases else None
    case_file = load_case_file(EVAL_DIR / f"{args.case_set}.json")
    result = asyncio.run(run_eval(provider, args.llm, case_ids, case_file=case_file,
                                  max_cost_usd=args.max_cost_usd))
    path = write_results(result, args.out)

    s = result["summary"]
    if result["run"].get("stopped_early"):
        print(f"STOPPED EARLY: {result['run']['stopped_early']}", file=sys.stderr)
    print(f"mode={args.llm} cases={s['cases']} passed={s['passed']} pass_rate={_fmt(s['pass_rate'], True)}")
    print(f"disposition acceptable={_fmt(s['disposition_acceptable_rate'], True)} exact={_fmt(s['disposition_exact_rate'], True)}"
          f" sar_recall={_fmt(s['sar_recall'], True)} false_sar={_fmt(s['false_sar_rate'], True)}")
    print(f"finding_recall={_fmt(s['required_finding_recall'], True)} tool_calls={_fmt(s['tool_call_correctness'], True)}"
          f" fallback_rate={_fmt(s['fallback_rate'], True)}")
    print(f"tokens in/out per case={s['mean_input_tokens']}/{s['mean_output_tokens']}"
          f"{' (estimated)' if s['tokens_estimated'] else ''} cost/case=${s['mean_cost_usd']}"
          f" latency mean/p95 ms={s['mean_latency_ms']}/{s['p95_latency_ms']} total cost=${s.get('total_cost_usd')}")
    for r in result["cases"]:
        failed = [c["name"] + ": " + c["detail"] for c in r["checks"] if not c["ok"]]
        print(f"  {'PASS' if r['passed'] else 'FAIL'} {r['id']} {r['actual']['disposition']:<10} "
              f"score={r['actual']['risk_score']} {'; '.join(failed)}")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
