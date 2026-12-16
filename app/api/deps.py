"""Текущий пользователь по заголовку Authorization"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User, UserRole

# auto_error=False: без заголовка схема сама отвечает 403, а нужен 401
bearer_scheme = HTTPBearer(auto_error=False)
BAD_TOKEN = "Недействительный токен"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Требуется авторизация")
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise _unauthorized(BAD_TOKEN)
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as error:
        raise _unauthorized(BAD_TOKEN) from error
    user = await db.get(User, user_id)
    if user is None or user.password_hash == "":
        # Пустой хеш: учётная запись закрыта
        raise _unauthorized("Пользователь не найден")
    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    # Без заголовка это гость, карточка всё равно открыта
    if credentials is None:
        return None
    return await get_current_user(credentials, db)


def require_buyer(user: User, detail: str) -> None:
    if user.role != UserRole.USER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
        )


async def require_admin(user: User = Depends(get_current_user)) -> User:
    # 403, не 401: токен верный, но роль не администратор
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав",
        )
    return user
