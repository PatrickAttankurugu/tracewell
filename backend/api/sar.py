from fastapi import APIRouter

router = APIRouter(prefix="/api/sar", tags=["sar"])


@router.get("/")
async def list_sars():
    return {"sars": []}
