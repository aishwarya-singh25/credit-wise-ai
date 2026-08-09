"""Admin login/logout. Session is a JWT stored in an httpOnly cookie so the
React admin app never touches the token directly (mitigates XSS token theft)."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.db.models import AdminUser
from app.schemas.admin import AdminMeOut, LoginRequest

router = APIRouter(prefix="/api/admin/auth", tags=["admin-auth"])

COOKIE_NAME = "session_token"


@router.post("/login", response_model=AdminMeOut)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AdminUser).where(AdminUser.email == payload.email))
    admin = result.scalar_one_or_none()
    if not admin or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    token = create_access_token(subject=admin.email)
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        max_age=settings.jwt_expire_minutes * 60,
    )
    return AdminMeOut(email=admin.email)


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/me", response_model=AdminMeOut)
async def me(admin: AdminUser = Depends(require_admin)):
    return AdminMeOut(email=admin.email)
