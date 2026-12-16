# SENTINEL

SENTINEL is a demo of a multi-agent AML investigation system. An alert comes in; six
agents on a LangGraph state machine screen the customer, check KYC data, look up the
rules that apply, analyse the transaction network and score the risk; a policy layer
then closes the case, sends it to a human, or drafts a suspicious activity report (SAR)
for a human to sign off. Every LLM path has a deterministic fallback, and the whole
graph is measured by an agent eval with per-step traces.

All data in this repository is synthetic or a paraphrase of public regulation. See
[docs/DATA.md](docs/DATA.md).

![Agent eval dashboard](docs/img/agent-eval.png)

## Architecture

```
alert -> triage -> research ------------\
                -> document analysis ----+-> risk assessment -> decision policy -> auto-close
                -> regulatory -----------+                                     -> escalate to a human
                -> network analysis ----/                                      -> SAR draft
```

| Agent | Deterministic tools it calls | LLM role (Gemini) |
|---|---|---|
| Research | sanctions and PEP search | adverse-media and link reasoning |
| Document | KYC consistency checks (name, expiry, missing documents) | document anomaly review |
| Regulatory | regulation lookup, reporting thresholds, due-diligence rules | obligations and gaps |
| Network analysis | transaction graph, six typology detectors | narrative of fund flows |
| Risk assessment | rule-based scorer (used when the model output is missing or invalid) | weighted score with reasoning |
| SAR | template draft (fallback) | SAR narrative |

- **Decision policy** (`backend/graph/policy.py`): score bands shared with the scorer,
  plus floors that a weighted sum cannot override: an exact sanctions match or a
  payment to a comprehensively sanctioned country goes to a SAR draft; a PEP, a possible
  sanctions match or a failed KYC check always goes to a human.
- **LLM providers** (`backend/agents/llm.py`): Gemini, a scripted fake for tests, or none.
  Agents never call a vendor SDK directly.
- **Tracing** (`backend/services/tracing.py`): each investigation records every step,
  LLM call (tokens, latency, cost, outcome) and tool call (arguments, result).
- **Streaming**: progress goes over Redis pub/sub to a WebSocket, so the UI shows each
  agent finishing in real time.
- **Stack**: FastAPI, LangGraph, google-genai, PostgreSQL, Redis, Next.js 16, React 19,
  Tailwind v4.

## Eval

16 hand-written cases, written separately from the demo seeder, with an expected
disposition, required and forbidden findings, required tool calls and SAR content
checks for each. Method and case list: [docs/EVAL.md](docs/EVAL.md).

| Configuration | Case pass rate | Acceptable disposition | SAR recall | False SAR | Tool calls | Fallback rate | Cost per case | Latency per case |
|---|---|---|---|---|---|---|---|---|
| Rule path, before the fixes the eval exposed | 5/16 (31.2%) | 37.5% | 0.0% | 0.0% | 100% | 100% | $0 | 71 ms |
| Rule path, after fixes | 11/16 (68.8%) | 75.0% | 42.9% | 0.0% | 100% | 100% | $0 | 20 ms |
| Scripted fake LLM (pipeline check only) | 8/16 | 75.0% | 42.9% | 0.0% | 100% | 19.5% | $0.0019 (estimated tokens) | 54 ms |
| Gemini 2.5 Flash | Not run yet: needs API key | | | | | | estimate below | |

Measured locally on 16 Dec 2026. Latency for the offline rows is graph overhead only and varies run to run on the same machine.
The scripted row checks that traces, token and cost accounting, fallbacks and the SAR
content check work; its quality numbers are not a model measurement (its SAR narrative
is canned, so the SAR check correctly fails it).

**Cost estimate for the real model, not measured.** The prompts the agents build come
to about 5,500 input tokens per investigation (measured as characters divided by 4 in
the scripted run). With real model outputs feeding later prompts, expect 8,000 to
15,000 input tokens and 2,000 to 9,000 output tokens (thinking included) per
investigation. At list prices for gemini-2.5-flash (USD 0.30 per million input, 2.50
per million output) that is about 1 to 3 US cents per investigation, under 50 cents for
the 16-case run. Check current prices before quoting.

Run it:

```bash
pip install -r backend/requirements.txt
python -m backend.eval.run --llm fallback     # rule path, no model, free
python -m backend.eval.run --llm scripted     # fake LLM, verifies the pipeline
GEMINI_API_KEY=... python -m backend.eval.run --llm gemini   # real model
```

Results are written to `backend/eval/results/` and shown at `/evaluation`, where each
case opens into a step-by-step trace.

### What the eval found

The first run exposed four defects: the decision node and the risk scorer used
different thresholds, so the rule path could never reach a SAR; expired IDs stored as
plain dates were silently never flagged; a PEP did not trigger enhanced due diligence;
and hard findings had no policy floor. All four are fixed and covered by tests. The
five remaining failures (typology cases that escalate instead of drafting a SAR, and an
importer labelled as layering) are left as found. Details in [docs/EVAL.md](docs/EVAL.md).

## Run locally

Needs Python 3.11 and Node 20, or Docker.

```bash
cp .env.example .env          # leave GEMINI_API_KEY empty to run on the fallbacks
docker compose up -d
curl -X POST http://localhost:8000/api/v1/seed
# dashboard http://localhost:3000, API docs http://localhost:8000/docs
```

Tests: `python -m pytest -q` (36 tests) and `cd frontend && npm run typecheck && npm run build`.
CI runs both, plus the two offline evals, on every push.

Deployment: [deploy/README.md](deploy/README.md). Not deployed yet.

## What I would change

- **Let the agents choose tools.** Today each agent calls a fixed set of deterministic
  tools, so "tool-call correctness" guards against graph regressions; it does not test
  a model's tool selection. The next version would give the research and network
  agents function-calling and score their choices.
- **A second, independent case set.** The current 16 cases found the defects above, so
  they are now a development set. A fresh set written by someone else, run once, would
  give a real held-out number.
- **Score the scorer.** Typology weights are hand-set. Calibrating them needs labelled
  outcomes, which synthetic data cannot provide.
- **Fix the layering detector.** Three or more counterparty countries is not layering
  on its own; it should require matched in-and-out flows through unrelated parties.
- **LLM-judged SAR quality.** The SAR check confirms the draft names the subject and the
  typology. A rubric-based review (with human-labelled examples) would test whether the
  narrative is accurate and complete.
- **Authentication.** The demo is open because it holds synthetic data only.

## License

MIT. See [LICENSE](LICENSE).
