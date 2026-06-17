from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.case_note import CaseNote
from backend.models.investigation import Investigation
from backend.models.audit_log import AuditLog

router = APIRouter(prefix="/api/v1/investigations", tags=["Case Notes"])


class CaseNoteCreate(BaseModel):
    body: str
    author_name: str = "Analyst"
    author_id: UUID | None = None


@router.get("/{investigation_id}/notes")
async def list_notes(investigation_id: UUID, db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(CaseNote)
        .where(CaseNote.investigation_id == investigation_id)
        .order_by(CaseNote.created_at.desc())
    )).scalars().all()
    return [
        {
            "id": str(n.id),
            "author_name": n.author_name,
            "body": n.body,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.post("/{investigation_id}/notes", status_code=201)
async def create_note(
    investigation_id: UUID, note: CaseNoteCreate, db: AsyncSession = Depends(get_db)
):
    inv = (await db.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    case_note = CaseNote(
        investigation_id=investigation_id,
        author_id=note.author_id,
        author_name=note.author_name,
        body=note.body,
    )
    db.add(case_note)
    db.add(AuditLog(
        investigation_id=investigation_id, agent="human",
        action="case_note_added", details={"author": note.author_name},
    ))
    await db.commit()
    await db.refresh(case_note)
    return {
        "id": str(case_note.id),
        "author_name": case_note.author_name,
        "body": case_note.body,
        "created_at": case_note.created_at.isoformat() if case_note.created_at else None,
    }
