import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.admin_auth import require_admin
from backend.config import settings
from backend.database import engine, Base
from backend.models import *  # noqa: F401 - register all models with Base
from backend.api import (
    alerts, investigations, dashboard, sar, customers, websocket, network,
    notes, analysts, evaluation, copilot,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Tracewell starting up...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created.")
    yield
    await engine.dispose()
    logger.info("Tracewell shutting down...")


app = FastAPI(
    title=settings.APP_NAME,
    description="Autonomous Compliance AI System - Multi-Agent Financial Crime Investigation Platform",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(alerts.router)
app.include_router(investigations.router)
app.include_router(dashboard.router)
app.include_router(sar.router)
app.include_router(customers.router)
app.include_router(network.router)
app.include_router(notes.router)
app.include_router(analysts.router)
app.include_router(evaluation.router)
app.include_router(copilot.router)
app.include_router(websocket.router)


@app.get("/health", tags=["health"])
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME, "version": "3.0.0"}


@app.post("/api/v1/seed", tags=["admin"], dependencies=[Depends(require_admin)])
async def seed_data():
    """Wipe and re-seed the database with demo data. Needs the X-Admin-Token header;
    disabled when ADMIN_TOKEN is unset."""
    from backend.seed import seed_database
    await seed_database()
    return {"status": "seeded", "message": "Demo data created successfully"}
