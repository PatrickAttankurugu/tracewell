# Data provenance

Tracewell uses no customer data, no employer data and no data from any real financial
institution. Everything falls into one of three groups.

| Data | Where | Provenance |
|---|---|---|
| Demo customers, transactions, alerts, analysts | `backend/seed.py` | Synthetic. Generated at seed time. Banks, companies and counterparties are invented names. Phone numbers use the 555 fictional range; analyst emails use the `tracewell.demo` domain. |
| Sanctions and PEP lists | `backend/data/watchlists/` | Synthetic, marked `"synthetic": true` per entry. The list names imitate the style of public lists (UN, OFAC, EU), but these entries do not appear on them. |
| Eval cases | `backend/eval/cases.json` | Synthetic, written by hand for the eval. |
| Regulation summaries | `backend/data/regulations/` | Paraphrased summaries of public regulatory texts (FATF Recommendations, US BSA and FinCEN rules, EU AML directives, Nigerian AML law and CBN regulations). Not legal advice and not official copies; check the official source before relying on a figure. |
| High-risk country list | `backend/agents/network.py` | Based on public FATF lists. It is a snapshot and goes out of date; production use needs the current FATF publication. |

Any resemblance of a synthetic name to a real person or organisation is coincidental.

## Audit, 16 Dec 2026

Before this branch the seed data used real bank names (Nigerian and international
banks) and real companies as counterparties, including as the counterparty in a
round-tripping scenario. The watchlists attached sanctions listings and political
offices to realistic personal names. A production compose file named a lapsed personal
domain. All of these were replaced with invented names or environment variables.

The code, data, docs and git history (all commits, all branches) were searched for
the author's employer, its clients and its products. Nothing was found. The frontend
`public/` folder holds only the default Next.js icons; there were no screenshots.
