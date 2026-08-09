"""Shared FastAPI dependencies: DB session (re-exported) and the admin-auth
guard used by every /api/admin/* route."""
from fastapi import Cookie, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends

from app.core.security import decode_access_token
from app.db.models import AdminUser
from app.db.session import get_db

__all__ = ["get_db", "require_admin"]


async def require_admin(
    db: AsyncSession = Depends(get_db),
    session_token: str | None = Cookie(default=None),
) -> AdminUser:
    if not session_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    email = decode_access_token(session_token)
    if not email:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    result = await db.execute(select(AdminUser).where(AdminUser.email == email))
    admin = result.scalar_one_or_none()
    if not admin:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin account not found")
    return admin
