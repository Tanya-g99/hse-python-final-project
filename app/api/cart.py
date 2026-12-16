"""Корзина"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.catalog import Product
from app.models.user import User, UserRole
from app.schemas.cart import CartIn, CartItemOut, CartPage, CartUpdate

router = APIRouter(prefix="/cart", tags=["cart"])


def _buyer(user: User) -> None:
    if user.role != UserRole.USER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Корзина только у покупателя")


def _line(item: CartItem) -> CartItemOut:
    return CartItemOut(
        id=item.id,
        product_id=item.product_id,
        name=item.product.name,
        price=item.product.price,
        quantity=item.quantity,
        line_sum=item.product.price * item.quantity,
    )


def _query(user_id: int, category_id: int | None):
    query = select(CartItem).where(CartItem.user_id == user_id)
    if category_id is not None:
        query = query.join(Product).where(Product.category_id == category_id)
    return query


@router.get("", response_model=CartPage)
async def list_cart(
    category_id: int | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    # Читает только свою корзину
    user: User = Depends(get_current_user),
) -> CartPage:
    _buyer(user)
    query = _query(user.id, category_id)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    sum_query = (
        select(func.coalesce(func.sum(Product.price * CartItem.quantity), 0))
        .select_from(CartItem)
        .join(Product)
        .where(CartItem.user_id == user.id)
    )
    if category_id is not None:
        sum_query = sum_query.where(Product.category_id == category_id)
    cart_sum = await db.scalar(sum_query)
    rows = await db.scalars(
        query.options(selectinload(CartItem.product))
        .order_by(CartItem.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    return CartPage(
        items=[_line(item) for item in rows],
        total=total or 0,
        page=page,
        size=size,
        sum=Decimal(cart_sum or 0),
    )


@router.post("", response_model=CartItemOut, status_code=status.HTTP_201_CREATED)
async def add_to_cart(
    body: CartIn,
    db: AsyncSession = Depends(get_db),
    # Добавляет только покупатель
    user: User = Depends(get_current_user),
) -> CartItemOut:
    _buyer(user)
    product = await db.get(Product, body.product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
    item = await db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id,
            CartItem.product_id == body.product_id,
        )
    )
    if item is None:
        item = CartItem(user_id=user.id, product_id=body.product_id, quantity=body.quantity)
        db.add(item)
    else:
        # Вторая строка не создаётся
        item.quantity += body.quantity
    await db.commit()
    saved = await db.scalar(
        select(CartItem)
        .where(CartItem.id == item.id)
        .options(selectinload(CartItem.product))
    )
    return _line(saved)


@router.patch("/{item_id}", response_model=CartItemOut)
async def update_cart_item(
    item_id: int,
    body: CartUpdate,
    db: AsyncSession = Depends(get_db),
    # Меняет количество только владелец
    user: User = Depends(get_current_user),
) -> CartItemOut:
    _buyer(user)
    item = await db.scalar(
        select(CartItem)
        .where(CartItem.id == item_id, CartItem.user_id == user.id)
        .options(selectinload(CartItem.product))
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Позиция не найдена")
    item.quantity = body.quantity
    await db.commit()
    saved = await db.scalar(
        select(CartItem)
        .where(CartItem.id == item.id)
        .options(selectinload(CartItem.product))
    )
    return _line(saved)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cart_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет позицию только владелец
    user: User = Depends(get_current_user),
) -> None:
    _buyer(user)
    item = await db.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.user_id == user.id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Позиция не найдена")
    await db.delete(item)
    await db.commit()
