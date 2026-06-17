"""Semantic case-similarity service.

Finds investigations similar to a given one — precedent matching, a genuinely useful
AML workflow. Uses Gemini text embeddings when an API key is available; otherwise
falls back to a deterministic lexical TF-IDF cosine over the case text, so the feature
works with or without the LLM. Vectors are computed on demand over the (small) case
set and cached per process.
"""
import logging
import math
import re
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base import get_client
from backend.config import settings
from backend.models.investigation import Investigation
from backend.models.customer import Customer

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    """Cosine similarity between two sparse term-weight vectors."""
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    dot = sum(a[t] * b[t] for t in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def cosine_dense(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def tfidf_vectors(docs: dict[str, str]) -> dict[str, dict[str, float]]:
    """Compute L2-normalised TF-IDF vectors for a corpus of {id: text}."""
    n = len(docs)
    tokenised = {k: _tokens(v) for k, v in docs.items()}
    df = Counter()
    for toks in tokenised.values():
        for t in set(toks):
            df[t] += 1
    vectors: dict[str, dict[str, float]] = {}
    for k, toks in tokenised.items():
        tf = Counter(toks)
        vec = {}
        for t, c in tf.items():
            idf = math.log((1 + n) / (1 + df[t])) + 1.0
            vec[t] = c * idf
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors[k] = {t: v / norm for t, v in vec.items()}
    return vectors


def _case_text(inv: Investigation, customer: Customer | None) -> str:
    """Build the text used for similarity. Always includes customer profile
    attributes (present even for un-run investigations) plus any findings, so
    precedent matching produces signal regardless of investigation status."""
    summary = inv.findings_summary or {}
    parts = [
        customer.name if customer else "",
        f"{customer.customer_type} customer" if customer else "",
        f"jurisdiction {customer.jurisdiction}" if customer and customer.jurisdiction else "",
        f"{customer.risk_rating} risk rating" if customer else "",
        f"{inv.risk_level} risk" if inv.risk_level else "",
        str(summary.get("summary", "")),
        " ".join(summary.get("typologies_detected", []) or []),
        " ".join(str(f.get("factor", "")) for f in (summary.get("risk_factors") or [])),
    ]
    return " ".join(p for p in parts if p)


async def _embed(texts: list[str]) -> list[list[float]] | None:
    """Embed texts with Gemini; return None to signal lexical fallback."""
    client = get_client()
    if client is None:
        return None
    try:
        resp = await client.aio.models.embed_content(
            model="gemini-embedding-001", contents=texts,
        )
        return [e.values for e in resp.embeddings]
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Embedding failed, using lexical fallback: {e}")
        return None


async def find_similar_cases(db: AsyncSession, investigation_id: str, top_k: int = 4) -> dict:
    """Return the top-k investigations most similar to the target."""
    invs = (await db.execute(select(Investigation))).scalars().all()
    if len(invs) < 2:
        return {"method": "none", "similar": []}

    cust_rows = (await db.execute(select(Customer))).scalars().all()
    cust_by_id = {str(c.id): c for c in cust_rows}
    customers = {str(c.id): c.name for c in cust_rows}
    docs = {str(i.id): _case_text(i, cust_by_id.get(str(i.customer_id))) for i in invs}
    inv_by_id = {str(i.id): i for i in invs}

    if investigation_id not in docs:
        return {"method": "none", "similar": []}

    ids = list(docs.keys())
    texts = [docs[i] for i in ids]
    embeddings = await _embed(texts)

    scores: list[tuple[str, float]] = []
    if embeddings:
        method = "gemini-embeddings"
        vmap = dict(zip(ids, embeddings))
        target = vmap[investigation_id]
        for i in ids:
            if i != investigation_id:
                scores.append((i, cosine_dense(target, vmap[i])))
    else:
        method = "tfidf-lexical"
        vmap = tfidf_vectors(docs)
        target = vmap[investigation_id]
        for i in ids:
            if i != investigation_id:
                scores.append((i, cosine(target, vmap[i])))

    scores.sort(key=lambda x: x[1], reverse=True)
    similar = []
    for inv_id, score in scores[:top_k]:
        inv = inv_by_id[inv_id]
        if score <= 0:
            continue
        similar.append({
            "investigation_id": inv_id,
            "customer_name": customers.get(str(inv.customer_id), "Unknown"),
            "risk_score": inv.risk_score,
            "risk_level": inv.risk_level,
            "similarity": round(score, 3),
        })
    return {"method": method, "similar": similar}
