"""Guard for admin and destructive endpoints (for example /api/v1/seed, which wipes and
re-creates the demo data).

The caller must send ``X-Admin-Token`` equal to the ADMIN_TOKEN environment variable.
When ADMIN_TOKEN is unset, these endpoints are disabled and always answer 403.
"""
import hmac

from fastapi import Header, HTTPException

from backend.config import settings


async def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    expected = settings.ADMIN_TOKEN
    if not expected:
        raise HTTPException(status_code=403, detail="Admin endpoints are disabled (ADMIN_TOKEN is not set).")
    if not x_admin_token or not hmac.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Missing or invalid X-Admin-Token.")
