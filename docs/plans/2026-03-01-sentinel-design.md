# SENTINEL - Autonomous Compliance AI Design

## Overview
SENTINEL is an autonomous AI system that performs end-to-end compliance investigations (KYC/AML) without human intervention for routine cases. It investigates alerts autonomously, gathers evidence, reasons about risk, and drafts SARs for human review.

## Tech Stack
- **Backend:** Python FastAPI + LangGraph
- **LLM:** Google Gemini
- **Database:** PostgreSQL + Redis
- **Frontend:** Next.js (React)
- **Infrastructure:** Docker Compose

## Architecture
Monorepo with three components: backend (FastAPI + LangGraph agents), frontend (Next.js dashboard), and Docker orchestration.

## LangGraph Agent Workflow
Alert → Triage → [Research | Document | Regulatory] (parallel) → Risk Assessment → Decision (auto-close / escalate / SAR draft)

### Agents
1. **Research Agent** — Watchlists, PEP databases, adverse media
2. **Document Agent** — KYC document extraction via Gemini multimodal
3. **Regulatory Agent** — RAG over compliance rules (CBN, FATF)
4. **Risk Assessment Agent** — Synthesizes findings, explainable risk scoring
5. **SAR Agent** — Drafts Suspicious Activity Reports

## Data Models
- Investigation, Alert, Customer, Finding, SARReport, AuditLog

## API
REST + WebSocket for real-time investigation progress. Key endpoints for alert ingestion, investigation management, SAR review workflow, and dashboard stats.

## Frontend Pages
- Overview dashboard, Investigation detail, SAR queue, Alert inbox
