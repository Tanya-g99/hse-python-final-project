"""История просмотров"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_buyer
from app.db.session import get_db
from app.models.user import User
from app.models.view import ProductView
from app.schemas.view import ProductViewOut

router = APIRouter(prefix="/views", tags=["views"])

KEEP_VIEWS = 20
BUYER_ONLY = "История только у покупателя"


def _out(view: ProductView) -> ProductViewOut:
    return ProductViewOut(
        id=view.id,
        product_id=view.product_id,
        name=view.product.name,
        viewed_at=view.viewed_at,
    )


async def remember_view(
    db: AsyncSession, user_id: int, product_id: int
) -> None:
    view = await db.scalar(
        select(ProductView).where(
            ProductView.user_id == user_id,
            ProductView.product_id == product_id,
        )
    )
    if view is None:
        db.add(ProductView(user_id=user_id, product_id=product_id))
    else:
        # Повторное открытие поднимает тот же товар наверх
        view.viewed_at = datetime.now(timezone.utc)
    await db.flush()
    # Хранится ограниченное число последних просмотренных товаров
    query = (
        select(ProductView.id)
        .where(ProductView.user_id == user_id)
        .order_by(ProductView.viewed_at.desc(), ProductView.id.desc())
        .offset(KEEP_VIEWS)
    )
    old_ids = list(await db.scalars(query))
    if old_ids:
        await db.execute(
            delete(ProductView).where(ProductView.id.in_(old_ids))
        )
    await db.commit()


@router.get("", response_model=list[ProductViewOut])
async def list_views(
    db: AsyncSession = Depends(get_db),
    # Читает только свою историю
    user: User = Depends(get_current_user),
) -> list[ProductViewOut]:
    require_buyer(user, BUYER_ONLY)
    rows = await db.scalars(
        select(ProductView)
        .where(ProductView.user_id == user.id)
        .options(selectinload(ProductView.product))
        .order_by(ProductView.viewed_at.desc(), ProductView.id.desc())
    )
    return [_out(item) for item in rows]


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def clear_views(
    db: AsyncSession = Depends(get_db),
    # Очищает только свою историю
    user: User = Depends(get_current_user),
) -> None:
    require_buyer(user, BUYER_ONLY)
    await db.execute(delete(ProductView).where(ProductView.user_id == user.id))
    await db.commit()


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_view(
    view_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет запись только владелец
    user: User = Depends(get_current_user),
) -> None:
    require_buyer(user, BUYER_ONLY)
    view = await db.get(ProductView, view_id)
    if view is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Просмотр не найден"
        )
    if view.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Чужая история"
        )
    await db.delete(view)
    await db.commit()
