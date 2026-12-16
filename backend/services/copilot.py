"""Tracewell Copilot: an agentic compliance analyst assistant.

A compliance officer asks a natural-language question; the LLM decides which
read-only tools to call against the live system, the tools execute, and the model
synthesises a grounded answer. This is real function-calling (not a scripted bot).

The model comes from the same provider layer as the agents (``get_provider()``): Claude
by default, Gemini when LLM_PROVIDER=gemini. Without a configured model it degrades to
a deterministic intent router that maps common
questions onto the same tools and templates an answer: so the copilot still works
in the public demo and upgrades to full agentic reasoning when a key is present.
"""
import json
import logging

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import get_client
from backend.agents.llm import AnthropicProvider, GeminiProvider, get_provider
from backend.config import settings
from backend.models.investigation import Investigation
from backend.models.customer import Customer
from backend.models.alert import Alert
from backend.models.sar_report import SARReport

logger = logging.getLogger(__name__)


# ---- Tools (read-only views over the live data) -----------------------------

async def tool_compliance_overview(db: AsyncSession, **_) -> dict:
    """High-level counts across the platform."""
    total_inv = (await db.execute(select(func.count(Investigation.id)))).scalar() or 0
    high = (await db.execute(select(func.count(Investigation.id)).where(
        Investigation.risk_level.in_(["high", "critical"])))).scalar() or 0
    sars = (await db.execute(select(func.count(SARReport.id)))).scalar() or 0
    alerts = (await db.execute(select(func.count(Alert.id)))).scalar() or 0
    avg = (await db.execute(select(func.avg(Investigation.risk_score)).where(
        Investigation.risk_score.isnot(None)))).scalar()
    return {
        "total_investigations": total_inv, "high_or_critical": high,
        "total_alerts": alerts, "sar_reports": sars,
        "average_risk_score": round(avg, 1) if avg else None,
    }


async def tool_top_risk_investigations(db: AsyncSession, limit: int = 5, **_) -> dict:
    rows = (await db.execute(
        select(Investigation, Customer.name)
        .join(Customer, Customer.id == Investigation.customer_id)
        .where(Investigation.risk_score.isnot(None))
        .order_by(desc(Investigation.risk_score)).limit(limit)
    )).all()
    return {"investigations": [
        {"id": str(inv.id), "customer": name, "risk_score": inv.risk_score,
         "risk_level": inv.risk_level, "status": inv.status}
        for inv, name in rows
    ]}


async def tool_search_investigations_by_typology(db: AsyncSession, typology: str = "", **_) -> dict:
    invs = (await db.execute(select(Investigation).where(
        Investigation.findings_summary.isnot(None)))).scalars().all()
    customers = {str(c.id): c.name for c in (await db.execute(select(Customer))).scalars().all()}
    matches = []
    for inv in invs:
        tps = (inv.findings_summary or {}).get("typologies_detected", []) or []
        if any(typology.lower().replace(" ", "_") in str(t).lower() for t in tps):
            matches.append({"id": str(inv.id), "customer": customers.get(str(inv.customer_id), "?"),
                            "risk_score": inv.risk_score, "typologies": tps})
    return {"typology": typology, "matches": matches, "count": len(matches)}


async def tool_sar_status(db: AsyncSession, **_) -> dict:
    rows = (await db.execute(
        select(SARReport.status, func.count(SARReport.id)).group_by(SARReport.status))).all()
    return {"sar_by_status": {r[0]: r[1] for r in rows}}


async def tool_customer_lookup(db: AsyncSession, name: str = "", **_) -> dict:
    if not name:
        return {"customers": []}
    rows = (await db.execute(select(Customer).where(
        Customer.name.ilike(f"%{name}%")).limit(5))).scalars().all()
    return {"customers": [
        {"id": str(c.id), "name": c.name, "type": c.customer_type,
         "jurisdiction": c.jurisdiction, "risk_rating": c.risk_rating} for c in rows]}


TOOLS = {
    "compliance_overview": tool_compliance_overview,
    "top_risk_investigations": tool_top_risk_investigations,
    "search_investigations_by_typology": tool_search_investigations_by_typology,
    "sar_status": tool_sar_status,
    "customer_lookup": tool_customer_lookup,
}

# Function declarations (Gemini shape). Claude tools are derived from these below.
TOOL_DECLARATIONS = [
    {"name": "compliance_overview",
     "description": "Get high-level platform counts: total/high-risk investigations, alerts, SARs, average risk score.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "top_risk_investigations",
     "description": "List the highest risk-scored investigations with their customer and status.",
     "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "description": "How many to return (default 5)."}}}},
    {"name": "search_investigations_by_typology",
     "description": "Find investigations where a given money-laundering typology was detected (e.g. structuring, layering, round_tripping, rapid_movement, high_risk_jurisdiction).",
     "parameters": {"type": "object", "properties": {"typology": {"type": "string"}}, "required": ["typology"]}},
    {"name": "sar_status",
     "description": "Count Suspicious Activity Reports by lifecycle status (draft, under_review, approved, filed, etc.).",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "customer_lookup",
     "description": "Look up customers by (partial) name and return their risk profile.",
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
]

CLAUDE_TOOLS = [
    {"name": d["name"], "description": d["description"], "input_schema": d["parameters"]}
    for d in TOOL_DECLARATIONS
]

SYSTEM_PROMPT = (
    "You are Tracewell Copilot, an AML/KYC compliance analyst assistant embedded in a "
    "financial-crime investigation platform. Answer the analyst's questions by calling "
    "the provided tools to ground every claim in live system data. Be concise and "
    "factual. When you cite figures, they must come from tool results. If a question is "
    "outside compliance/the platform, say so briefly. Never invent data."
)


async def run_copilot(db: AsyncSession, message: str, history: list[dict] | None = None) -> dict:
    """Answer a question, using LLM function-calling when available, else intent routing."""
    provider = get_provider()
    try:
        if isinstance(provider, AnthropicProvider):
            return await _agentic_claude(provider, db, message, history or [])
        client = get_client() if isinstance(provider, GeminiProvider) else None
        if client is None:
            return await _fallback_router(db, message)
        return await _agentic(client, db, message, history or [])
    except Exception as e:  # noqa: BLE001
        logger.error(f"Copilot LLM error, falling back: {e}")
        result = await _fallback_router(db, message)
        result["degraded"] = True
        return result


async def _agentic_claude(provider: AnthropicProvider, db: AsyncSession, message: str,
                          history: list[dict]) -> dict:
    messages: list[dict] = []
    for turn in history[-6:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        text = str(turn.get("content", "")).strip()
        if not text:
            continue
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"] += "\n\n" + text
        else:
            messages.append({"role": role, "content": text})
    if messages and messages[0]["role"] == "assistant":
        messages.pop(0)
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] += "\n\n" + message
    else:
        messages.append({"role": "user", "content": message})

    tool_trace: list[dict] = []

    async def execute(name: str, args: dict):
        fn = TOOLS.get(name)
        tool_trace.append({"tool": name, "args": args})
        if fn is None:
            return {"error": "unknown tool"}
        return await fn(db, **args)

    out = await provider.run_tool_loop(SYSTEM_PROMPT, messages, CLAUDE_TOOLS, execute)
    answer = out["text"] or "I gathered the data but could not finalise a summary: please rephrase."
    return {"answer": answer, "tools_used": tool_trace, "mode": "agentic", "model": out["model"],
            "usage": {"input_tokens": out["input_tokens"], "output_tokens": out["output_tokens"],
                      "cost_usd": out["cost_usd"]}}


async def _agentic(client, db: AsyncSession, message: str, history: list[dict]) -> dict:
    from google.genai import types

    tools = [types.Tool(function_declarations=TOOL_DECLARATIONS)]
    cfg = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT, temperature=0.1, tools=tools,
    )
    contents = []
    for turn in history[-6:]:
        role = "user" if turn.get("role") == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=turn.get("content", ""))]))
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))

    tool_trace = []
    # Agent loop: let the model call tools until it produces a final text answer.
    for _ in range(5):
        resp = await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL, contents=contents, config=cfg)
        cand = resp.candidates[0]
        calls = [p.function_call for p in cand.content.parts if getattr(p, "function_call", None)]
        if not calls:
            return {"answer": resp.text or "", "tools_used": tool_trace, "mode": "agentic"}
        contents.append(cand.content)
        for call in calls:
            fn = TOOLS.get(call.name)
            args = dict(call.args) if call.args else {}
            result = await fn(db, **args) if fn else {"error": "unknown tool"}
            tool_trace.append({"tool": call.name, "args": args})
            contents.append(types.Content(role="user", parts=[types.Part.from_function_response(
                name=call.name, response={"result": result})]))
    return {"answer": "I gathered the data but could not finalise a summary: please rephrase.",
            "tools_used": tool_trace, "mode": "agentic"}


async def _fallback_router(db: AsyncSession, message: str) -> dict:
    """Keyword intent router used when no LLM is configured. Maps to the same tools."""
    m = message.lower()
    tool_trace = []

    async def call(name, **kw):
        tool_trace.append({"tool": name, "args": kw})
        return await TOOLS[name](db, **kw)

    if any(w in m for w in ["highest", "top", "riskiest", "most risk"]):
        data = await call("top_risk_investigations", limit=5)
        lines = [f"{i['customer']}: {i['risk_score']}/100 ({i['risk_level']})" for i in data["investigations"]]
        answer = "Highest-risk investigations:\n" + "\n".join(f"• {l}" for l in lines) if lines else "No scored investigations yet."
    elif "sar" in m:
        data = await call("sar_status")
        by = data["sar_by_status"]
        answer = "SAR reports by status:\n" + ("\n".join(f"• {k.replace('_',' ')}: {v}" for k, v in by.items()) if by else "No SARs yet.")
    elif any(t in m for t in ["structuring", "layering", "round", "rapid", "jurisdiction", "typolog"]):
        typ = next((t for t in ["structuring", "layering", "round_tripping", "rapid_movement", "high_risk_jurisdiction"] if t.split("_")[0] in m), "structuring")
        data = await call("search_investigations_by_typology", typology=typ)
        answer = f"Found {data['count']} investigation(s) with {typ.replace('_',' ')} detected."
    elif any(w in m for w in ["overview", "summary", "how many", "stats", "status", "total"]):
        data = await call("compliance_overview")
        answer = (f"Platform overview: {data['total_investigations']} investigations "
                  f"({data['high_or_critical']} high/critical), {data['total_alerts']} alerts, "
                  f"{data['sar_reports']} SARs, average risk {data['average_risk_score']}.")
    else:
        data = await call("compliance_overview")
        answer = (f"I can help with risk, investigations, typologies and SARs. Currently tracking "
                  f"{data['total_investigations']} investigations and {data['sar_reports']} SARs. "
                  f"Try: 'show the highest-risk cases' or 'how many SARs are filed?'")
    return {"answer": answer, "tools_used": tool_trace, "mode": "intent-router"}
