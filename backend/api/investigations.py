from fastapi import APIRouter

router = APIRouter(prefix="/api/investigations", tags=["investigations"])


@router.get("/")
async def list_investigations():
    return {"investigations": []}
