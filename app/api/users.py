"""Пользователи"""

import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.order import Order
from app.models.user import User, UserRole
from app.models.view import ProductView
from app.schemas.auth import RoleIn, UserOut

router = APIRouter(prefix="/users", tags=["users"])

MISSING_USER = "Пользователь не найден"
LAST_ADMIN = "Последний администратор"


@router.patch("/{user_id}/role", response_model=UserOut)
async def update_role(
    user_id: int,
    body: RoleIn,
    db: AsyncSession = Depends(get_db),
    # Назначает роль только администратор
    _: User = Depends(require_admin),
) -> UserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=MISSING_USER
        )
    if user.role == UserRole.ADMIN and body.role == UserRole.USER:
        admins = await db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.ADMIN)
        )
        # Последнего администратора нельзя сделать покупателем
        if admins == 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=LAST_ADMIN,
            )
    user.role = body.role
    await db.commit()
    await db.refresh(user)
    return user


async def _last_admin(user: User, db: AsyncSession) -> None:
    if user.role != UserRole.ADMIN:
        return
    admins = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.ADMIN)
    )
    # Последнего администратора нельзя удалить
    if admins == 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=LAST_ADMIN,
        )


async def _close_account(user: User, db: AsyncSession) -> None:
    # Заказы и отзывы остаются, имя автора больше не настоящее
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.execute(delete(ProductView).where(ProductView.user_id == user.id))
    user.first_name = "Покупатель"
    user.last_name = "Удалён"
    user.login = f"del{user.id}{secrets.token_hex(4)}"
    user.password_hash = ""
    user.refresh_token_hash = None
    user.refresh_expires_at = None
    user.role = UserRole.USER


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет свою учётную запись. Чужую удаляет только администратор
    current: User = Depends(get_current_user),
) -> None:
    if current.id != user_id and current.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Недостаточно прав"
        )
    user = await db.get(User, user_id)
    if user is None or user.password_hash == "":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=MISSING_USER
        )
    await _last_admin(user, db)
    orders = await db.scalar(
        select(func.count()).select_from(Order).where(Order.user_id == user.id)
    )
    if orders:
        await _close_account(user, db)
    else:
        await db.delete(user)
    await db.commit()
