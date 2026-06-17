# SENTINEL - Autonomous Compliance AI

An autonomous AI system that performs end-to-end KYC/AML compliance investigations. SENTINEL doesn't just flag risks — it investigates them autonomously, gathering evidence from multiple sources, reasoning about risk, and drafting Suspicious Activity Reports (SARs) for human review.

## The Problem

Banks assign 10-15% of full-time equivalents to KYC/AML compliance, yet only 2% of global financial crime flows are detected. Nigerian banks were fined over $10.7 million in 2024 for compliance failures. The current model doesn't scale.

## The Solution

Six specialized AI agents orchestrated by LangGraph work in concert to perform autonomous compliance investigations:

| Agent | Role |
|-------|------|
| **Research Agent** | Searches sanctions lists, PEP databases, and adverse media |
| **Document Agent** | Analyzes KYC documents using Gemini's multimodal AI |
| **Regulatory Agent** | RAG over compliance rules (CBN, FATF, Nigerian regulations) |
| **Network Analysis Agent** | Graph-based analysis of the transaction network to surface laundering typologies (structuring, layering, fan-in/fan-out) |
| **Risk Assessment Agent** | Synthesizes findings with explainable risk scoring |
| **SAR Agent** | Drafts Suspicious Activity Reports when risk threshold is met |

## Architecture

```
Alert → Triage → [Research | Document | Regulatory | Network Analysis] (parallel) → Risk Assessment → Decision
                                                                                      ├─ Low → Auto-close
                                                                                      ├─ Medium → Escalate
                                                                                      └─ High → SAR Draft
```

## What's new in 3.0

- **SENTINEL Copilot** — an agentic AML analyst assistant. Ask in natural language ("show the highest-risk cases", "how many SARs are filed?", "find structuring cases") and the LLM uses **real function-calling** to query live system tools and synthesise a grounded answer, showing which tools it called. Degrades to a deterministic intent router (same tools) without an API key.
- **Model Evaluation dashboard** — precision / recall / F1 of the typology-detection engine scored against the labeled seed scenarios (ground truth), with per-class metrics and a ground-truth-vs-prediction breakdown. Measured model quality, not just shipped.
- **Explainable Risk Attribution** — a waterfall view showing how each weighted factor accumulates into the final risk score, for audit-grade transparency.
- **Semantic case similarity** — "similar past cases" precedent matching using Gemini text embeddings (cosine similarity) with a TF-IDF lexical fallback.
- **Regulator-grade SAR PDF export** — download a formatted NFIU/CBN-style Suspicious Activity Report.

## What's new in 2.0

- **Genuine LLM intelligence** — real Google Gemini analysis (current `google-genai` SDK, native JSON mode), with a deterministic rule-based engine as both the scoring backbone and an automatic fallback. The system produces complete, explainable investigations even when the LLM is rate-limited or offline.
- **Live investigation theater** — watch the agents work in real time. Progress streams agent-by-agent over a Redis pub/sub → WebSocket pipeline as each one completes.
- **Analytics dashboard** — recharts visualisations: 30-day alert/investigation trend, risk-distribution donut, typology frequency, and the SAR filing pipeline.
- **Full SAR lifecycle** — generate a SAR from an investigation, then a maker/checker workflow (draft → review → approved → filed with the NFIU) with reference numbers and regulatory filing deadlines.
- **Case management** — analyst case ownership/assignment and a free-text case-note journal (the compliance system of record).
- **Polish** — dark mode, toast notifications, friendly error states.
- **Tests** — pytest coverage of the typology-detection engine and rule-based scoring.

> **Auth note:** SENTINEL is intentionally explorable without a login wall for demo purposes. Analyst identity and the maker/checker split are modelled in the data layer and are SSO-ready; gating the public demo behind credentials would only add friction.

## Tech Stack

- **Backend:** Python FastAPI + LangGraph (6 agents, parallel fan-out with state reducers)
- **AI:** Google Gemini (`google-genai`) with deterministic fallback
- **Database:** PostgreSQL + Redis (pub/sub for live streaming)
- **Frontend:** Next.js 16 + React 19 + TailwindCSS v4 + recharts
- **Infrastructure:** Docker Compose (dev + prod), Caddy reverse proxy with automatic TLS

## Quick Start

### Prerequisites
- Docker and Docker Compose
- (Optional) Google Gemini API key for AI-powered analysis

### Run

```bash
# Clone the repository
git clone https://github.com/PatrickAttankurugu/sentinel-ai.git
cd sentinel-ai

# Set up environment (optional - works without API key in mock mode)
cp .env.example .env
# Edit .env to add your GEMINI_API_KEY

# Start all services
docker-compose up -d

# Seed the database with sample data
docker exec sentinel-backend-1 python -m scripts.seed

# Access the application
# Dashboard: http://localhost:3000
# API Docs:  http://localhost:8000/docs
# Health:    http://localhost:8000/health
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/alerts` | Ingest new alert (auto-triggers investigation) |
| `GET` | `/api/v1/investigations` | List investigations |
| `GET` | `/api/v1/investigations/:id` | Investigation detail with findings |
| `POST` | `/api/v1/investigations/:id/approve` | Human sign-off |
| `GET` | `/api/v1/dashboard/stats` | Dashboard metrics |
| `GET` | `/api/v1/sar` | List SAR reports |
| `POST` | `/api/v1/sar/:id/submit` | Submit SAR after review |
| `WS` | `/ws/investigations/:id` | Real-time investigation progress |

## Regulatory Coverage

- Central Bank of Nigeria (CBN) AML/CFT Regulations
- FATF 40 Recommendations
- Money Laundering (Prevention and Prohibition) Act, 2022
- Nigerian Financial Intelligence Unit (NFIU) reporting requirements
- ECOWAS sanctions screening

## Contributing

Contributions are welcome! Please open an issue or submit a pull request.

## License

MIT License - see [LICENSE](LICENSE) for details.
