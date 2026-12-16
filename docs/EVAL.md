# Agent eval

## What it replaces

The earlier "Model Evaluation" page scored the typology rule engine against scenarios
that the demo seeder had generated. The same code wrote the questions and the answers,
so the 1.0 scores it showed measured nothing. That code is removed.

## The case set

`backend/eval/cases.json` holds 16 hand-written cases. They were written on
16 Dec 2026, separately from `backend/seed.py`, with different subjects, amounts,
counterparties and structures. About half are adversarial: cases the seeder never
produces, built to catch a system that over-reacts or under-reacts.

| Kind | Cases |
|---|---|
| Should close | C01 salaried individual, C11 family remittances to a listed country, C14 diversified importer, C16 market trader |
| Should go to a human | C05 sanctions name near-miss, C06 direct PEP, C07 PEP-linked company, C13 KYC data failures, C15 critical alert on a payroll company |
| Should draft a SAR | C02 USD structuring, C03 NGN structuring at medium priority, C04 exact sanctions match, C08 layering, C09 pass-through account, C10 round-tripping, C12 payments to a comprehensively sanctioned country |

Each case records:

- `expected.disposition`: what a competent AML analyst would decide from the facts, and
  `acceptable` when more than one outcome is defensible (C11, C14, C15, C16).
- `required_findings` and `forbidden_findings`, for example `typology:structuring`,
  `sanctions_hit`, `doc:id_expired`, `dd:EDD`.
- `required_tool_calls`, with argument checks (the sanctions search must use the
  customer's name; the regulation lookup must use the customer's jurisdiction).
- `sar_must_mention`: terms the SAR draft has to contain when a SAR is expected.

Dates are stored as offsets ("3 days ago"), so detectors see the same timing on every
run. Every person, company and transaction is synthetic.

## The runner

`python -m backend.eval.run --llm <mode>` builds each case into the graph's initial
state and runs the real LangGraph graph (`backend/graph/workflow.py`) with no
database. A trace is attached through a context variable, so every node, LLM call and
tool call lands in it:

- per step: start time, latency, error, fallback flag and reason
- per LLM call: agent, provider, model, outcome (`ok`, `error`, `parse_error`),
  input and output tokens, latency, cost in USD
- per tool call: tool name, arguments, result summary, latency

Modes:

| Mode | What runs | What it tells you |
|---|---|---|
| `fallback` | No model. Every agent uses its deterministic path. | Quality of the rule engines, the decision policy and the graph. |
| `scripted` | A fake LLM with canned replies, no network. | That tracing, token and cost accounting, fallback recording and the SAR checks work. Not a quality number. |
| `anthropic` | Real Claude calls (needs `ANTHROPIC_API_KEY`; model from `--model` or `ANTHROPIC_MODEL`, effort from `--effort` or `ANTHROPIC_EFFORT`). | The model's effect on dispositions, SAR quality, cost and latency. |
| `gemini` | Real Gemini calls (needs `GEMINI_API_KEY`). | The same, for Gemini. |

`--fail-agents RiskAssessmentAgent` (scripted mode) forces errors to exercise the
fallbacks. `--max-cost-usd 4` stops a paid run before the next case when the spend so
far plus the costliest case so far would pass the budget, and records why in
`run.stopped_early`. Results go to `backend/eval/results/<name>.json`; the dashboard at
`/evaluation` reads them and shows each case's trace step by step.

## Scoring

A case passes when all of these hold:

1. the disposition is in the acceptable set
2. every required finding is present
3. no forbidden finding is present
4. every required tool call was made with the right arguments
5. for an expected SAR that was drafted: the draft names the subject and the typology

Run-level metrics: case pass rate, disposition accuracy, SAR recall, false SAR rate,
required-finding recall, tool-call correctness, fallback rate (share of LLM-backed agent
steps that ended on the rule path), tokens, cost and latency per investigation, and
typology detector precision and recall on these cases.

## What the eval found

The first run on the deterministic path passed 5 of 16 cases, with SAR recall 0%. The
traces showed four defects:

1. **Route and recommendation disagreed.** The risk scorer recommended a SAR from a
   score of 50; the decision node only routed to a SAR from 75 and escalated from 40.
   Nothing could reach a SAR on the rule path. Fixed with one shared set of bands in
   `backend/graph/policy.py`.
2. **Expired IDs were never flagged.** KYC dates stored as plain dates (`2025-01-10`)
   are naive; comparing them with an aware "now" raised `TypeError`, which the check
   swallowed. The seeder's own "Expired!" customer had never been flagged. Fixed and
   covered by a regression test.
3. **A PEP did not trigger enhanced due diligence.** FATF Recommendation 12 requires
   EDD for a PEP on its own. Fixed in the regulatory agent.
4. **No policy floors.** An exact sanctions match or a payment to a comprehensively
   sanctioned country was left to a weighted sum; a PEP or a failed KYC check could be
   auto-closed. Added floors in `backend/graph/policy.py`.

After the fixes the same path passes 11 of 16. Both runs are kept in
`backend/eval/results/` (`baseline-before-fixes.json`, `fallback.json`).

**Caveat.** These cases were used to find the defects, so the 11 of 16 is now a
development-set number, not a held-out one. The next step is a second case set written
by someone else and run once.

## Claude run (16 Dec 2026)

`claude-sonnet-5-5` at effort medium passed 13 of 16 cases (SAR recall 100%, false SAR
rate 22.2%, no fallbacks), at $0.135 and 50 s per investigation on average, $2.16 for the
run (`backend/eval/results/anthropic.json`). The model's scores fixed the four typology
escalations listed below; the two PEP cases (C06, C07) went to a SAR draft where a human
review is expected. The caveat above applies: this is a development-set number.

## Remaining failures, left as found

On the rule path:

- C02, C03, C09, C10: structuring, pass-through and round-tripping are detected, but the
  rule scorer gives them 30 to 40 points, so they escalate to a human instead of drafting
  a SAR. That is conservative, and it is still a miss against the expected outcome.
- C14: the layering detector fires whenever counterparties span three or more countries,
  so a normal importer is labelled layering.

These were not tuned away. Changing weights until the set passes would only teach the
engine this set.
