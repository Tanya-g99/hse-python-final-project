"""Регистрация, вход, смена пароля и обновление токена"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.core.time import as_utc
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import (
    LoginIn,
    PasswordIn,
    RefreshIn,
    RegisterIn,
    TokenOut,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


async def _issue_tokens(db: AsyncSession, user: User) -> TokenOut:
    settings = get_settings()
    refresh_token = new_refresh_token()
    user.refresh_token_hash = hash_token(refresh_token)
    user.refresh_expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_days
    )
    await db.commit()
    return TokenOut(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=refresh_token,
    )


@router.post(
    "/register", response_model=UserOut, status_code=status.HTTP_201_CREATED
)
async def register(
    body: RegisterIn, db: AsyncSession = Depends(get_db)
) -> User:
    # Роль с клиента не принимаем: при регистрации она всегда user
    exists = await db.scalar(select(User).where(User.login == body.login))
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь уже существует",
        )
    if body.email is not None:
        taken = await db.scalar(select(User).where(User.email == body.email))
        if taken is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Почта уже существует",
            )
    user = User(
        first_name=body.first_name,
        last_name=body.last_name,
        login=body.login,
        email=body.email,
        password_hash=hash_password(body.password),
        role=UserRole.USER,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)) -> TokenOut:
    # Один ответ и если логина нет, и если пароль неверный
    user = await db.scalar(select(User).where(User.login == body.login))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    return await _issue_tokens(db, user)


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    body: RefreshIn, db: AsyncSession = Depends(get_db)
) -> TokenOut:
    user = await db.scalar(
        select(User).where(
            User.refresh_token_hash == hash_token(body.refresh_token)
        )
    )
    if user is None or user.refresh_expires_at is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный refresh-токен",
        )
    if as_utc(user.refresh_expires_at) <= datetime.now(timezone.utc):
        user.refresh_token_hash = None
        user.refresh_expires_at = None
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Срок refresh-токена истёк",
        )
    # Старый refresh в базе уже не хранится: записывается хеш нового
    return await _issue_tokens(db, user)


@router.post("/password", response_model=UserOut)
async def change_password(
    body: PasswordIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Старый пароль не подошёл",
        )
    user.password_hash = hash_password(body.new_password)
    # Старый refresh больше не действует, нужно войти заново
    user.refresh_token_hash = None
    user.refresh_expires_at = None
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> User:
    return user
