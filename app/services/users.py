"""Учётная запись администратора при старте"""

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db import session as db_session
from app.models.user import User, UserRole


async def ensure_admin() -> None:
    if db_session.SessionLocal is None:
        raise RuntimeError("База ещё не открыта")
    settings = get_settings()
    async with db_session.SessionLocal() as session:
        existing = await session.scalar(
            select(User).where(User.login == settings.admin_login)
        )
        if existing is not None:
            return
        session.add(
            User(
                first_name=settings.admin_first_name,
                last_name=settings.admin_last_name,
                login=settings.admin_login,
                password_hash=hash_password(settings.admin_password),
                role=UserRole.ADMIN,
            )
        )
        await session.commit()
