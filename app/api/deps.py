from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import decode_access_token
from app.db.session import AsyncSession, get_async_session
from app.models import User, UserRole
from app.repositories import UserRepository

bearer = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    session: AsyncSession = Depends(get_async_session),
) -> User:
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный токен")

    telegram_id = payload.get("sub")
    if not telegram_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный токен")

    repo = UserRepository(session)
    user = await repo.get_by_telegram_id(int(telegram_id))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден")
    return user

async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Требуются права администратора")
    return current_user
