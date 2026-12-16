"""Назначение роли"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import RoleIn, UserOut

router = APIRouter(prefix="/users", tags=["users"])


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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")
    if user.role == UserRole.ADMIN and body.role == UserRole.USER:
        admins = await db.scalar(
            select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)
        )
        # Последнего администратора нельзя сделать покупателем
        if admins == 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Последний администратор",
            )
    user.role = body.role
    await db.commit()
    await db.refresh(user)
    return user
