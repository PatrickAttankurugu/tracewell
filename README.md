# SENTINEL - Autonomous Compliance AI

An autonomous AI system that performs end-to-end KYC/AML compliance investigations. SENTINEL doesn't just flag risks — it investigates them autonomously, gathering evidence from multiple sources, reasoning about risk, and drafting Suspicious Activity Reports (SARs) for human review.

## The Problem

Banks assign 10-15% of full-time equivalents to KYC/AML compliance, yet only 2% of global financial crime flows are detected. Nigerian banks were fined over $10.7 million in 2024 for compliance failures. The current model doesn't scale.

## The Solution

Five specialized AI agents orchestrated by LangGraph work in concert to perform autonomous compliance investigations:

| Agent | Role |
|-------|------|
| **Research Agent** | Searches sanctions lists, PEP databases, and adverse media |
| **Document Agent** | Analyzes KYC documents using Gemini's multimodal AI |
| **Regulatory Agent** | RAG over compliance rules (CBN, FATF, Nigerian regulations) |
| **Risk Assessment Agent** | Synthesizes findings with explainable risk scoring |
| **SAR Agent** | Drafts Suspicious Activity Reports when risk threshold is met |

## Architecture

```
Alert → Triage → [Research | Document | Regulatory] (parallel) → Risk Assessment → Decision
                                                                                      ├─ Low → Auto-close
                                                                                      ├─ Medium → Escalate
                                                                                      └─ High → SAR Draft
```

## Tech Stack

- **Backend:** Python FastAPI + LangGraph
- **AI:** Google Gemini
- **Database:** PostgreSQL + Redis
- **Frontend:** Next.js 14 + TailwindCSS
- **Infrastructure:** Docker Compose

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

## Target Market

- Tier 1 & 2 banks across Africa (Nigeria, South Africa, Kenya, Ghana, Egypt)
- Major fintechs (Flutterwave, OPay, Chipper Cash)
- Insurance companies and asset managers

## Revenue Model

- **Outcome-Based:** Per investigation closed
- **SaaS Subscription:** Monthly fee for banks
- **Hybrid:** Base subscription + per-case overage

## License

Proprietary - All rights reserved.
