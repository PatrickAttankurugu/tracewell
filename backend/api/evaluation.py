from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.services.evaluation import evaluate_detection_engine

router = APIRouter(prefix="/api/v1/evaluation", tags=["Evaluation"])


@router.get("/typology-engine")
async def typology_engine_eval(db: AsyncSession = Depends(get_db)):
    """Precision/recall/F1 of the typology-detection engine against the labeled
    seed scenarios (ground truth). Demonstrates measured model quality."""
    return await evaluate_detection_engine(db)
