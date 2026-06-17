from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.analyst import Analyst

router = APIRouter(prefix="/api/v1/analysts", tags=["Analysts"])


@router.get("/")
async def list_analysts(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Analyst).order_by(Analyst.name))).scalars().all()
    return [
        {"id": str(a.id), "name": a.name, "email": a.email, "role": a.role}
        for a in rows
    ]
