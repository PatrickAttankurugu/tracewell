# Tracewell

Tracewell is a demo of a multi-agent AML investigation system. An alert comes in; six
agents on a LangGraph state machine screen the customer, check KYC data, look up the
rules that apply, analyse the transaction network and score the risk; a policy layer
then closes the case, sends it to a human, or drafts a suspicious activity report (SAR)
for a human to sign off. The six agents run on Claude (Anthropic) by default. Every LLM
path has a deterministic fallback, and the whole graph is measured by an agent eval with
per-step traces.

Live demo: https://tracewell.patrickattankurugu.com (eval dashboard with per-case traces at
`/evaluation`).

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
| Research | sanctions and PEP search | how strong each hit is, and what is still unchecked |
| Document | KYC consistency checks (name, expiry, missing documents) | review of the KYC record's fields |
| Regulatory | regulation lookup, reporting thresholds, due-diligence rules | obligations and gaps |
| Network analysis | transaction graph, seven typology detectors | narrative of fund flows, and whether each detection holds |
| Risk assessment | rule-based scorer (used when the model output is missing or invalid) | weighted score with reasoning |
| SAR | template draft (fallback) | SAR narrative |

- **Decision policy** (`backend/graph/policy.py`), in three layers. Score bands shared
  with the scorer. Floors a score cannot lower: an exact sanctions match, a payment to a
  comprehensively sanctioned country or a detected laundering typology goes to a SAR
  draft; a PEP, a possible sanctions match or a failed KYC check always goes to a human.
  And a SAR basis: a draft must rest on at least one deterministic finding (a typology,
  a sanctions hit, a sanctioned jurisdiction), so a high model score with nothing under
  it goes to a human.
- **Grounded prompts** (`backend/agents/prompts.py`, `context.py`): each agent reasons
  over the data in its prompt and is told to say "not checked" for anything it was not
  given. The risk and SAR agents get the transactions and the typology evidence.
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

Two hand-written case sets. Each case has an expected disposition, required and forbidden
findings, required tool calls and, where a SAR is expected, terms the draft must contain.
Method: [docs/EVAL.md](docs/EVAL.md).

- **First set, C01 to C16** (`backend/eval/cases.json`), written 16 Dec 2026.
- **Second set, H01 to H14** (`backend/eval/heldout.json`), written 17 Dec 2026 by a
  reviewer who had read the engine and not the first set's cases, and committed before
  that day's fixes.

**Read the numbers with this in mind.** The only held-out number here is the first run of
the second set, before any fix: **9 of 14 on the rule path**. Every other row was measured
after fixes made with that set's failures in view, so it is a development-set number. A
perfect score on cases you have already studied says the known defects are fixed. It does
not say how the system does on the next unseen case.

| Run | Set | Cases passed | Acceptable disposition | SAR recall | False SAR | Fallback rate | Cost per case | Latency per case |
|---|---|---|---|---|---|---|---|---|
| Rule path, original engine | first | 5/16 | 37.5% | 0.0% | 0.0% | 100% | $0 | 71 ms |
| Rule path, after the 16 Dec fixes | first | 11/16 | 75.0% | 42.9% | 0.0% | 100% | $0 | 20 ms |
| Claude Sonnet 5.5, 16 Dec | first | 13/16 | 87.5% | 100% | 22.2% | 0.0% | $0.135 | 50.2 s |
| **Rule path, held out (before the 17 Dec fixes)** | second | **9/14** | 85.7% | 71.4% | 14.3% | 100% | $0 | 6 ms |
| Rule path, after the 17 Dec fixes | first | 16/16 | 100% | 100% | 0.0% | 100% | $0 | 6 ms |
| Rule path, after the 17 Dec fixes | second | 14/14 | 100% | 100% | 14.3% | 100% | $0 | 5 ms |
| Claude Sonnet 5.5, after the 17 Dec fixes | first | 16/16 | 100% | 100% | 0.0% | 1.2% | $0.096 | 36.7 s (p95 48.9 s) |
| Claude Sonnet 5.5, after the 17 Dec fixes | second | 14/14 | 100% | 100% | 0.0% | 0.0% | $0.097 | 36.2 s (p95 49.2 s) |

All Claude rows: `claude-sonnet-5-5`, effort medium, one run each. Result files are in
`backend/eval/results/` and on `/evaluation`, where each case opens into its trace. The
14.3% false SAR on the second set's rule path is one case (H06, a listed alias) where a
SAR draft is an accepted outcome but a human review was the expected one.

**What the second set found on its first run.** Five failures, four of them defects the
first set had already hinted at:

- H02: structuring was detected and still only escalated. The first set showed the same on
  four cases and it was left as found; a second, independent set repeating it made it a
  policy gap. A detected laundering typology now sets a SAR floor.
- H07: an exporter paid from four countries was labelled layering, the mirror of the
  importer in C14. The detector counted countries and compared total inflow with total
  outflow. It now needs at least two matched hops: an inbound sent on, within 5% of its
  amount, to a different counterparty within ten days.
- H12: the SAR draft could not name the counterparty, because the SAR agent was never
  given the transactions. It received the risk score and the other agents' summaries. It
  now gets the transactions and the typology evidence, and so does the template draft.
- H13: a funnel account (twelve senders in four days, then one wire abroad) was closed
  with a score of 5. There was no detector for it. There is now.
- H14: three buyers each paying a car dealer once was labelled structuring. Structuring
  now needs one party: cash, or the same counterparty.

**What I got wrong while fixing.** My first layering fix used a 72-hour hop window and
broke C08, where funds rest four to nine days between hops. My first funnel detector
flagged C16, a market trader who takes twenty small payments and pays a local wholesaler.
FinCEN's description of a funnel account has the money leave for a different geographic
area, and I had left that out. Both are fixed and both are tests now.

**False positives on ordinary activity.** The case sets cannot show how often a detector
fires on nothing, so I ran the detectors over 2,000 random ordinary accounts from the demo
seeder (12 transactions among ten counterparties, random direction and amount):

| Engine | Any typology | Layering | Rapid movement | Round-tripping |
|---|---|---|---|---|
| Original | 100.0% | 99.95% | 9.00% | 28.55% |
| After the fixes, amount tolerance 10% | 14.75% | 2.35% | 5.85% | 8.45% |
| After the fixes, amount tolerance 5% (shipped) | 8.25% | 0.65% | 3.25% | 5.05% |
| After the fixes, amount tolerance 2% | 3.30% | 0.20% | 1.10% | 2.00% |

The original layering rule fired on almost every account, which no case in the first set
had been written to catch. At 2% two real layering and round-tripping cases are missed,
so 5% is the setting. On this random data 5.65% of accounts still reach the SAR floor on
the rule path, nearly all from a chance out-and-back pair with one counterparty. That is
the detectors' known false-positive rate and it is not zero. A test pins it.

**The Claude runs after the fixes.** On average 13,578 input and 6,915 output tokens per
investigation on the first set (output includes thinking), 5.4 model calls per case. Cost
per investigation ranged from $0.063 to $0.138; the two runs cost $2.90 in total at list
prices (USD 2 per million input tokens, 10 per million output). Against the 16 Dec run
that is 32% fewer input tokens, 29% lower cost and 27% lower latency, because prompts no
longer carry the full transaction graph and every regulation that was looked up.

- The two PEP cases the first Claude run sent to a SAR (C06, C07) now score 35 and 40 and
  go to a human, and so does the new PEP associate case (H03, 35). The prompt now says PEP
  status is not suspicious activity by itself, and the SAR-basis rule would cap them anyway.
- The model under-scored three cases the policy floors then caught: an exact sanctions
  match (C04, 45), another exact match (H05, 45) and round-tripping (H09, 44). Floors after
  the model are doing real work.
- One model reply could not be parsed as JSON (the regulatory agent on C13), and that step
  fell back to its rule path. JSON is requested by instruction; see "What I would change".
- The Claude result files were produced in a container without git, so their commit field
  was filled in by hand: both ran on commit `86760c6`. After those runs the round-tripping
  rule was changed to match individual out-and-back pairs and the amount tolerance was
  tightened from 10% to 5%. The rule path was re-run and no case's detected typologies
  changed; the Claude runs were not repeated.

**Opus.** A single probe of one case (C02) on `claude-opus-5-5` at medium effort on 16 Dec
cost $0.53 and took 139 s, against $0.16 and 58 s for Sonnet 5.5 on the same case; both
passed. The full sets were not run on Opus.

The scripted row (a fake LLM, `backend/eval/results/scripted.json`) checks that traces,
token and cost accounting, fallbacks and the SAR content check work. Its quality numbers
are not a model measurement.

Run it:

```bash
pip install -r backend/requirements-dev.txt
python -m backend.eval.run --llm fallback                      # rule path, first set, free
python -m backend.eval.run --llm fallback --case-set heldout   # rule path, second set, free
python -m backend.eval.run --llm scripted                      # fake LLM, verifies the pipeline
ANTHROPIC_API_KEY=... python -m backend.eval.run --llm anthropic --max-cost-usd 3   # Claude
```

### What the first eval found (16 Dec)

The first run exposed four defects: the decision node and the risk scorer used
different thresholds, so the rule path could never reach a SAR; expired IDs stored as
plain dates were silently never flagged; a PEP did not trigger enhanced due diligence;
and hard findings had no policy floor. All four are fixed and covered by tests.

## Run locally

Needs Python 3.11 and Node 20, or Docker.

```bash
cp .env.example .env          # leave ANTHROPIC_API_KEY empty to run on the fallbacks
docker compose up -d
curl -X POST -H "X-Admin-Token: local-dev" http://localhost:8000/api/v1/seed
# dashboard http://localhost:3000, API docs http://localhost:8000/docs
```

Tests: `python -m pytest -q` (85 tests) and `cd frontend && npm run typecheck && npm run build`.
CI runs both, plus the offline evals on both case sets, on every push.

Deployment: [deploy/README.md](deploy/README.md). Live at https://tracewell.patrickattankurugu.com.

## What I would change

- **A third case set, written by someone else and run once.** Both sets here have now
  been used to fix things. The next honest number needs cases I have not seen.
- **Structured outputs in place of JSON by instruction.** One reply in 162 could not be
  parsed. A JSON schema on the response would remove that failure and the fence-stripping
  code with it.
- **Let the agents choose tools.** Each agent calls a fixed set of deterministic tools, so
  "tool-call correctness" guards against graph regressions; it does not test a model's
  tool selection.
- **A real name matcher.** Watchlist search is a word-overlap check that treats "tessa" as
  a match for "tessaro". It is a stand-in. Screening quality is measured properly in a
  separate project (AfricaPEP).
- **Reporting thresholds for more currencies.** Structuring is checked for NGN and USD
  only. Other currencies are skipped, which is safer than the old behaviour (the USD
  figure applied to everything) and still a gap.
- **Calibrate the scorer.** Typology points are hand-set, and the floors now decide most
  SAR routes on the rule path. Calibrating either needs labelled outcomes, which synthetic
  data cannot provide.
- **Round-tripping still fires on chance pairs.** One payment out and a similar one back
  from the same counterparty within 30 days is enough, and that happens by chance on
  about 5% of random accounts. Requiring a repeat, or a changed payment description,
  would cut it and would also miss single round trips like H09.
- **Tolerance and windows are judgement calls.** Five percent and ten days separate a
  hop from trade on these cases. Real data would move them.
- **LLM-judged SAR quality.** The SAR check confirms the draft names the subject and the
  typology. A rubric-based review against human-labelled examples would test whether the
  narrative is accurate and complete.
- **Authentication.** The demo is open because it holds synthetic data only; only the
  seed endpoint needs a token, and model-backed endpoints are rate limited.

## License

MIT. See [LICENSE](LICENSE).
