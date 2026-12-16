# Tracewell

Tracewell is a demo of a multi-agent AML investigation system. An alert comes in; six
agents on a LangGraph state machine screen the customer, check KYC data, look up the
rules that apply, analyse the transaction network and score the risk; a policy layer
then closes the case, sends it to a human, or drafts a suspicious activity report (SAR)
for a human to sign off. The six agents run on Claude (Anthropic) by default. Every LLM
path has a deterministic fallback, and the whole graph is measured by an agent eval with
per-step traces.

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

| Agent | Deterministic tools it calls | LLM role (Claude by default) |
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
- **LLM providers** (`backend/agents/llm.py`): Claude through the official `anthropic`
  SDK (default, `LLM_PROVIDER=anthropic`, model `claude-sonnet-5-5`, effort `medium`,
  server-side refusal fallback on), Gemini (`LLM_PROVIDER=gemini`), a scripted fake for
  tests, or none. Agents never call a vendor SDK directly. The Copilot uses the same
  provider (a Claude tool-use loop over five read-only data tools) and falls back to a
  keyword intent router when no model is configured or a call fails. Precedent matching
  uses Gemini embeddings only when `GEMINI_API_KEY` is set and lexical similarity
  otherwise; no embedding model ships in the image.
- **Admin endpoint**: POST `/api/v1/seed` wipes and re-creates the demo data. It needs an
  `X-Admin-Token` header equal to `ADMIN_TOKEN`, and is disabled when that is unset.
- **Public demo limits** (`backend/services/rate_limit.py`): the endpoints that can call
  a model (new alert, re-run, SAR draft, Copilot) are limited per client IP
  (`LLM_RATE_LIMIT_PER_IP` per `LLM_RATE_LIMIT_WINDOW_SECONDS`, default 5 per hour) and
  by a daily cap across all clients (`LLM_DAILY_CAP`, default 200 per UTC day). Over a
  limit the API answers 429 with `Retry-After`.
- **Tracing** (`backend/services/tracing.py`): each investigation records every step,
  LLM call (tokens, latency, cost, outcome) and tool call (arguments, result).
- **Streaming**: progress goes over Redis pub/sub to a WebSocket, so the UI shows each
  agent finishing in real time.
- **Stack**: FastAPI, LangGraph, anthropic, google-genai, PostgreSQL, Redis, Next.js 16, React 19,
  Tailwind v4.

## Eval

16 hand-written cases, written separately from the demo seeder, with an expected
disposition, required and forbidden findings, required tool calls and SAR content
checks for each. Method and case list: [docs/EVAL.md](docs/EVAL.md).

| Configuration | Case pass rate | Acceptable disposition | SAR recall | False SAR | Tool calls | Fallback rate | Cost per case | Latency per case |
|---|---|---|---|---|---|---|---|---|
| Rule path, before the fixes the eval exposed | 5/16 (31.2%) | 37.5% | 0.0% | 0.0% | 100% | 100% | $0 | 71 ms |
| Rule path, after fixes | 11/16 (68.8%) | 75.0% | 42.9% | 0.0% | 100% | 100% | $0 | 20 ms |
| Scripted fake LLM (pipeline check only) | 8/16 | 75.0% | 42.9% | 0.0% | 100% | 19.5% | $0.0118 (estimated tokens, priced as claude-sonnet-5-5) | 14 ms |
| Claude Sonnet 5.5 (`claude-sonnet-5-5`, effort medium) | 13/16 (81.2%) | 87.5% | 100% | 22.2% | 100% | 0.0% | $0.135 | 50.2 s (p95 63.8 s) |

All rows measured locally on 16 Dec 2026, n = 16 cases each. Latency for the offline rows
is graph overhead only and varies run to run on the same machine.

**The Claude row.** One run, `backend/eval/results/anthropic.json`. Tokens come from the
API usage field: on average 20,100 input and 9,466 output tokens per investigation
(output includes thinking), 5.5 model calls per case, no errors, no fallbacks. Cost per
investigation ranged from $0.091 (a case that closes) to $0.182 (a case that reaches a
SAR draft); the 16 cases cost $2.16 in total at list prices (USD 2 per million input
tokens, 10 per million output). Per-case tokens, cost and latency are in the result file
and on `/evaluation`.

What changed against the rule path: the model's risk scores move the four typology cases
(C02, C03, C09, C10) from "escalate" to a SAR draft, as expected. Two new failures
appeared: the direct PEP (C06) and the PEP-linked company (C07) went to a SAR draft where
the expected outcome is a human review. The policy floor guarantees a PEP is never
auto-closed; it does not stop a high model score from reaching a SAR. C14 (importer
labelled as layering) still fails, because that label comes from the rule detector. These
are left as found.

**Same caveat as above.** These 16 cases were used to find and fix the rule-path defects,
so they are a development set. The Claude number is not a held-out result.

**Opus.** A single probe of one case (C02) on `claude-opus-5-5` at medium effort cost
$0.53 and took 139 s, against $0.16 and 58 s for Sonnet 5.5 on the same case; both
passed. The full set was not run on Opus. Set `ANTHROPIC_MODEL=claude-opus-5-5` to use it.
The scripted row checks that traces, token and cost accounting, fallbacks and the SAR
content check work; its quality numbers are not a model measurement (its SAR narrative
is canned, so the SAR check correctly fails it).

Run it:

```bash
pip install -r backend/requirements-dev.txt
python -m backend.eval.run --llm fallback     # rule path, no model, free
python -m backend.eval.run --llm scripted     # fake LLM, verifies the pipeline
ANTHROPIC_API_KEY=... python -m backend.eval.run --llm anthropic --max-cost-usd 4   # Claude
GEMINI_API_KEY=... python -m backend.eval.run --llm gemini   # Gemini
```

Results are written to `backend/eval/results/` and shown at `/evaluation`, where each
case opens into a step-by-step trace.

### What the eval found

The first run exposed four defects: the decision node and the risk scorer used
different thresholds, so the rule path could never reach a SAR; expired IDs stored as
plain dates were silently never flagged; a PEP did not trigger enhanced due diligence;
and hard findings had no policy floor. All four are fixed and covered by tests. The
five remaining failures on the rule path (typology cases that escalate instead of drafting a SAR, and an
importer labelled as layering) are left as found. Details in [docs/EVAL.md](docs/EVAL.md).

## Run locally

Needs Python 3.11 and Node 20, or Docker.

```bash
cp .env.example .env          # leave ANTHROPIC_API_KEY empty to run on the fallbacks
docker compose up -d
curl -X POST -H "X-Admin-Token: local-dev" http://localhost:8000/api/v1/seed
# dashboard http://localhost:3000, API docs http://localhost:8000/docs
```

Tests: `python -m pytest -q` (62 tests) and `cd frontend && npm run typecheck && npm run build`.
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
- **Route PEP cases to a human.** With Claude, two PEP cases scored into the SAR band.
  A PEP alone should cap the outcome at human review unless there is separate evidence
  of suspicious activity; that needs a policy rule and a case that tests it.
- **Fix the layering detector.** Three or more counterparty countries is not layering
  on its own; it should require matched in-and-out flows through unrelated parties.
- **LLM-judged SAR quality.** The SAR check confirms the draft names the subject and the
  typology. A rubric-based review (with human-labelled examples) would test whether the
  narrative is accurate and complete.
- **Authentication.** The demo is open because it holds synthetic data only; only the
  seed endpoint needs a token, and model-backed endpoints are rate limited.

## License

MIT. See [LICENSE](LICENSE).
