# Tracewell Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build an autonomous compliance AI system with 5 LangGraph agents, FastAPI backend, PostgreSQL/Redis, and Next.js dashboard: fully Dockerized.

**Architecture:** Monorepo with backend (FastAPI + LangGraph orchestrating 5 Gemini-powered agents), frontend (Next.js), PostgreSQL for persistence, Redis for caching/agent state. LangGraph manages the investigation workflow as a directed graph with parallel agent execution.

**Tech Stack:** Python 3.11, FastAPI, LangGraph, Google Gemini, SQLAlchemy, Alembic, PostgreSQL, Redis, Next.js 14, TailwindCSS, shadcn/ui, Docker Compose

---

### Task 1: Project Scaffolding & Docker Infrastructure

**Files:**
- Create: `tracewell/backend/requirements.txt`
- Create: `tracewell/backend/main.py`
- Create: `tracewell/backend/config.py`
- Create: `tracewell/backend/__init__.py`
- Create: `tracewell/frontend/package.json`
- Create: `tracewell/docker-compose.yml`
- Create: `tracewell/backend/Dockerfile`
- Create: `tracewell/frontend/Dockerfile`
- Create: `tracewell/.env.example`
- Create: `tracewell/.gitignore`

**Step 1: Create backend requirements.txt**

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
sqlalchemy==2.0.35
alembic==1.13.2
asyncpg==0.29.0
redis==5.1.0
langgraph==0.2.0
langchain-google-genai==2.0.0
langchain-core==0.3.0
python-dotenv==1.0.1
pydantic==2.9.0
pydantic-settings==2.5.0
httpx==0.27.0
python-multipart==0.0.9
websockets==13.0
celery==5.4.0
```

**Step 2: Create backend config.py**

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "Tracewell"
    DATABASE_URL: str = "postgresql+asyncpg://tracewell:tracewell@db:5432/tracewell"
    REDIS_URL: str = "redis://redis:6379/0"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    SECRET_KEY: str = "change-me-in-production"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    LOG_LEVEL: str = "INFO"

    class Config:
        env_file = ".env"

settings = Settings()
```

**Step 3: Create backend main.py (FastAPI app)**

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from backend.config import settings
from backend.database import engine, Base
from backend.api import alerts, investigations, dashboard, sar

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()

app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(alerts.router, prefix="/api/v1", tags=["Alerts"])
app.include_router(investigations.router, prefix="/api/v1", tags=["Investigations"])
app.include_router(dashboard.router, prefix="/api/v1", tags=["Dashboard"])
app.include_router(sar.router, prefix="/api/v1", tags=["SAR"])

@app.get("/health")
async def health():
    return {"status": "healthy", "service": settings.APP_NAME}
```

**Step 4: Create docker-compose.yml**

```yaml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: tracewell
      POSTGRES_PASSWORD: tracewell
      POSTGRES_DB: tracewell
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql+asyncpg://tracewell:tracewell@db:5432/tracewell
      - REDIS_URL=redis://redis:6379/0
      - GEMINI_API_KEY=${GEMINI_API_KEY}
    depends_on:
      - db
      - redis
    volumes:
      - ./backend:/app
    command: uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://localhost:8000
    depends_on:
      - backend
    volumes:
      - ./frontend:/app
      - /app/node_modules

volumes:
  pgdata:
```

**Step 5: Create Dockerfiles, .env.example, .gitignore**

**Step 6: Init git, commit**

```bash
cd tracewell && git init && git add -A && git commit -m "feat: project scaffolding with Docker infrastructure"
```

---

### Task 2: Database Models & Migrations

**Files:**
- Create: `tracewell/backend/database.py`
- Create: `tracewell/backend/models/__init__.py`
- Create: `tracewell/backend/models/alert.py`
- Create: `tracewell/backend/models/investigation.py`
- Create: `tracewell/backend/models/customer.py`
- Create: `tracewell/backend/models/finding.py`
- Create: `tracewell/backend/models/sar_report.py`
- Create: `tracewell/backend/models/audit_log.py`
- Create: `tracewell/backend/schemas/__init__.py`
- Create: `tracewell/backend/schemas/alert.py`
- Create: `tracewell/backend/schemas/investigation.py`
- Create: `tracewell/backend/schemas/customer.py`
- Create: `tracewell/backend/schemas/sar.py`

**Step 1: Create database.py with async engine**

SQLAlchemy async engine + session factory + Base declarative.

**Step 2: Create all 6 models**

Investigation (id, alert_id, customer_id, status enum, risk_score, risk_level, findings_summary JSONB, started_at, completed_at), Alert (id, type enum, source, customer_id, raw_data JSONB, priority, processed bool), Customer (id, name, type enum, jurisdiction, risk_rating, kyc_data JSONB), Finding (id, investigation_id FK, agent_type enum, finding_type, evidence JSONB, confidence_score, created_at), SARReport (id, investigation_id FK, narrative text, risk_indicators JSONB, status enum, reviewed_by, submitted_at), AuditLog (id, investigation_id FK, agent, action, details JSONB, timestamp).

**Step 3: Create Pydantic schemas for request/response**

**Step 4: Commit**

```bash
git add -A && git commit -m "feat: database models and Pydantic schemas"
```

---

### Task 3: API Endpoints (CRUD)

**Files:**
- Create: `tracewell/backend/api/__init__.py`
- Create: `tracewell/backend/api/alerts.py`
- Create: `tracewell/backend/api/investigations.py`
- Create: `tracewell/backend/api/dashboard.py`
- Create: `tracewell/backend/api/sar.py`
- Create: `tracewell/backend/api/websocket.py`
- Create: `tracewell/backend/api/deps.py`

**Step 1: Create dependency injection (deps.py)**

AsyncSession dependency via `get_db()`.

**Step 2: Create alerts router**

- `POST /alerts`: ingest alert, auto-create investigation, trigger LangGraph workflow
- `GET /alerts`: list alerts with pagination/filtering

**Step 3: Create investigations router**

- `GET /investigations`: list with status/risk filters
- `GET /investigations/{id}`: full detail with findings, audit trail
- `POST /investigations/{id}/approve`: human sign-off
- `GET /investigations/{id}/timeline`: agent action timeline

**Step 4: Create dashboard router**

- `GET /dashboard/stats`: total investigations, resolution rate, avg time, risk distribution
- `GET /dashboard/recent`: recent activity feed

**Step 5: Create SAR router**

- `GET /sar`: list SAR drafts
- `GET /sar/{id}`: full SAR detail
- `POST /sar/{id}/submit`: submit after human review
- `PUT /sar/{id}`: edit SAR narrative

**Step 6: Create WebSocket endpoint for real-time investigation updates**

**Step 7: Commit**

```bash
git add -A && git commit -m "feat: REST API endpoints and WebSocket support"
```

---

### Task 4: LangGraph Investigation Workflow

**Files:**
- Create: `tracewell/backend/graph/__init__.py`
- Create: `tracewell/backend/graph/state.py`
- Create: `tracewell/backend/graph/workflow.py`
- Create: `tracewell/backend/graph/nodes.py`

**Step 1: Define InvestigationState (state.py)**

```python
from typing import TypedDict, Optional
from enum import Enum

class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class InvestigationState(TypedDict):
    investigation_id: str
    alert_data: dict
    customer_data: dict
    triage_result: Optional[dict]
    research_findings: Optional[dict]
    document_findings: Optional[dict]
    regulatory_findings: Optional[dict]
    risk_assessment: Optional[dict]
    risk_level: Optional[RiskLevel]
    risk_score: Optional[float]
    sar_draft: Optional[dict]
    decision: Optional[str]
    errors: list[str]
```

**Step 2: Create graph nodes (nodes.py)**

Functions: `triage_node`, `research_node`, `document_node`, `regulatory_node`, `risk_assessment_node`, `decision_node`, `sar_node`, `auto_close_node`, `escalation_node`. Each reads from state, calls its agent, writes findings back.

**Step 3: Build workflow graph (workflow.py)**

```python
from langgraph.graph import StateGraph, END, Send

def build_investigation_graph():
    graph = StateGraph(InvestigationState)
    graph.add_node("triage", triage_node)
    graph.add_node("research", research_node)
    graph.add_node("document_analysis", document_node)
    graph.add_node("regulatory", regulatory_node)
    graph.add_node("risk_assessment", risk_assessment_node)
    graph.add_node("decision", decision_node)
    graph.add_node("sar_generation", sar_node)
    graph.add_node("auto_close", auto_close_node)
    graph.add_node("escalation", escalation_node)

    graph.set_entry_point("triage")
    graph.add_conditional_edges("triage", fan_out_agents)
    graph.add_edge("research", "risk_assessment")
    graph.add_edge("document_analysis", "risk_assessment")
    graph.add_edge("regulatory", "risk_assessment")
    graph.add_edge("risk_assessment", "decision")
    graph.add_conditional_edges("decision", route_decision, {
        "low": "auto_close",
        "medium": "escalation",
        "high": "sar_generation",
        "critical": "sar_generation",
    })
    graph.add_edge("sar_generation", END)
    graph.add_edge("auto_close", END)
    graph.add_edge("escalation", END)

    return graph.compile()
```

**Step 4: Commit**

```bash
git add -A && git commit -m "feat: LangGraph investigation workflow with state management"
```

---

### Task 5: AI Agents Implementation

**Files:**
- Create: `tracewell/backend/agents/__init__.py`
- Create: `tracewell/backend/agents/base.py`
- Create: `tracewell/backend/agents/research.py`
- Create: `tracewell/backend/agents/document.py`
- Create: `tracewell/backend/agents/regulatory.py`
- Create: `tracewell/backend/agents/risk_assessment.py`
- Create: `tracewell/backend/agents/sar.py`
- Create: `tracewell/backend/agents/prompts.py`

**Step 1: Create base agent class**

BaseAgent with Gemini client init, structured output parsing, error handling, audit logging.

**Step 2: Create Research Agent**

Searches: sanctions/watchlists (OFAC, UN, EU), PEP databases, adverse media (simulated sources for now). Returns structured findings with confidence scores.

**Step 3: Create Document Agent**

Uses Gemini multimodal to analyze KYC documents: extract names, dates, ID numbers, detect inconsistencies. Returns extracted data + anomaly flags.

**Step 4: Create Regulatory Agent**

RAG over a local regulatory knowledge base (seeded with CBN AML/CFT regulations, FATF recommendations, Nigerian compliance requirements). Uses vector similarity search via pgvector or simple text matching.

**Step 5: Create Risk Assessment Agent**

Synthesizes findings from all 3 agents. Produces: risk_score (0-100), risk_level, risk_factors list, reasoning chain (explainable AI).

**Step 6: Create SAR Agent**

Generates SAR narrative from investigation findings. Follows FinCEN/CBN SAR format: subject info, suspicious activity description, supporting evidence.

**Step 7: Create prompts.py with all agent system prompts**

**Step 8: Commit**

```bash
git add -A && git commit -m "feat: 5 specialized AI agents with Gemini integration"
```

---

### Task 6: Regulatory Knowledge Base (Seed Data)

**Files:**
- Create: `tracewell/backend/data/regulations/cbn_aml_cft.json`
- Create: `tracewell/backend/data/regulations/fatf_recommendations.json`
- Create: `tracewell/backend/data/regulations/nigerian_compliance.json`
- Create: `tracewell/backend/data/watchlists/sample_pep.json`
- Create: `tracewell/backend/data/watchlists/sample_sanctions.json`
- Create: `tracewell/backend/services/knowledge_base.py`

**Step 1: Create seed regulation data (JSON)**

Key CBN AML/CFT rules, FATF 40 recommendations summary, Nigerian reporting thresholds.

**Step 2: Create sample watchlist data**

Sample PEP entries, sample sanctions entries for testing.

**Step 3: Create knowledge_base.py service**

Simple text search + Gemini embedding for regulatory lookups. Loads from JSON files.

**Step 4: Commit**

```bash
git add -A && git commit -m "feat: regulatory knowledge base with seed data"
```

---

### Task 7: Next.js Frontend Dashboard

**Files:**
- Create: `tracewell/frontend/` (full Next.js app with app router)
- Key pages: dashboard, investigations, investigation detail, SAR queue, alerts

**Step 1: Initialize Next.js with TypeScript, TailwindCSS, shadcn/ui**

```bash
npx create-next-app@latest frontend --typescript --tailwind --app --src-dir
```

**Step 2: Create layout with sidebar navigation**

Sidebar: Overview, Investigations, SAR Queue, Alerts, Settings. Header with search + notifications.

**Step 3: Create Overview dashboard page**

Cards: Active Investigations, Completed Today, Avg Resolution Time, SAR Drafts Pending. Charts: Risk distribution pie chart, investigations over time line chart.

**Step 4: Create Investigations list page**

Table with: ID, Customer, Type, Status, Risk Level, Started, Actions. Filters: status, risk level, date range. Pagination.

**Step 5: Create Investigation detail page**

Tabs: Overview, Timeline, Evidence, SAR. Real-time status via WebSocket. Agent findings cards. Risk breakdown visualization.

**Step 6: Create SAR queue page**

List of draft SARs. Click to review. Approve/Edit/Reject actions.

**Step 7: Create Alert inbox page**

Incoming alerts. Priority sorting. Quick-investigate action.

**Step 8: Commit**

```bash
git add -A && git commit -m "feat: Next.js dashboard with all pages"
```

---

### Task 8: Integration, Testing & Docker Verification

**Step 1: Wire up alert ingestion → LangGraph trigger**

When POST /alerts creates an investigation, launch the LangGraph workflow async.

**Step 2: Wire up WebSocket for real-time updates**

Each agent node broadcasts progress via Redis pub/sub → WebSocket.

**Step 3: Add sample data seeder script**

`scripts/seed.py`: creates sample customers, alerts, investigations for demo.

**Step 4: Test full Docker stack**

```bash
docker-compose up --build
```

Verify: health endpoint, create alert, watch investigation flow, check dashboard.

**Step 5: Commit**

```bash
git add -A && git commit -m "feat: full integration with seeder and Docker verification"
```

---

### Task 9: GitHub Setup & Push

**Step 1: Create GitHub repo**

```bash
gh repo create tracewell-ai --public --description "Autonomous Compliance AI - KYC/AML investigation system"
```

**Step 2: Add README.md with project overview**

**Step 3: Push to GitHub**

```bash
git remote add origin <repo-url>
git push -u origin main
```
