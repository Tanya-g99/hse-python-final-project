"""Корзина"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_buyer
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.catalog import Product
from app.models.user import User
from app.schemas.cart import CartIn, CartItemOut, CartPage, CartUpdate
from app.services.pricing import (
    active_promotions,
    best_percent,
    percent_for,
    sale_price,
    sale_price_column,
)

router = APIRouter(prefix="/cart", tags=["cart"])

BUYER_ONLY = "Корзина только у покупателя"
MISSING_ITEM = "Позиция не найдена"


def _line(item: CartItem, unit_price: Decimal) -> CartItemOut:
    return CartItemOut(
        id=item.id,
        product_id=item.product_id,
        name=item.product.name,
        price=unit_price,
        quantity=item.quantity,
        line_sum=unit_price * item.quantity,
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
    require_buyer(user, BUYER_ONLY)
    query = _query(user.id, category_id)
    promotions = await active_promotions(db)
    sale = sale_price_column(promotions)
    # Сумма по всему отбору, не по одной странице
    total_sum = (
        select(func.coalesce(func.sum(sale * CartItem.quantity), 0))
        .select_from(CartItem)
        .join(Product, CartItem.product_id == Product.id)
        .where(CartItem.user_id == user.id)
    )
    if category_id is not None:
        total_sum = total_sum.where(Product.category_id == category_id)
    cart_sum = Decimal(str(await db.scalar(total_sum) or 0)).quantize(
        Decimal("0.01")
    )
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.scalars(
        query.options(selectinload(CartItem.product))
        .order_by(CartItem.id)
        .offset((page - 1) * size)
        .limit(size)
    )
    lines = [
        _line(
            item,
            sale_price(
                item.product.price, percent_for(item.product, promotions)
            ),
        )
        for item in rows
    ]
    return CartPage(
        items=lines,
        total=total or 0,
        page=page,
        size=size,
        sum=cart_sum,
    )


@router.post(
    "", response_model=CartItemOut, status_code=status.HTTP_201_CREATED
)
async def add_to_cart(
    body: CartIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    # Добавляет только покупатель
    user: User = Depends(get_current_user),
) -> CartItemOut:
    require_buyer(user, BUYER_ONLY)
    product = await db.get(Product, body.product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден"
        )
    item = await db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id,
            CartItem.product_id == body.product_id,
        )
    )
    if item is None:
        item = CartItem(
            user_id=user.id, product_id=body.product_id, quantity=body.quantity
        )
        db.add(item)
        response.status_code = status.HTTP_201_CREATED
    else:
        # Вторая строка не создаётся, количество меняется в уже существующей
        item.quantity += body.quantity
        response.status_code = status.HTTP_200_OK
    await db.commit()
    saved = await db.scalar(
        select(CartItem)
        .where(CartItem.id == item.id)
        .options(selectinload(CartItem.product))
    )
    return _line(
        saved,
        sale_price(
            saved.product.price, await best_percent(db, saved.product_id)
        ),
    )


@router.patch("/{item_id}", response_model=CartItemOut)
async def update_cart_item(
    item_id: int,
    body: CartUpdate,
    db: AsyncSession = Depends(get_db),
    # Меняет количество только владелец
    user: User = Depends(get_current_user),
) -> CartItemOut:
    require_buyer(user, BUYER_ONLY)
    item = await db.scalar(
        select(CartItem)
        .where(CartItem.id == item_id, CartItem.user_id == user.id)
        .options(selectinload(CartItem.product))
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=MISSING_ITEM
        )
    item.quantity = body.quantity
    await db.commit()
    saved = await db.scalar(
        select(CartItem)
        .where(CartItem.id == item.id)
        .options(selectinload(CartItem.product))
    )
    return _line(
        saved,
        sale_price(
            saved.product.price, await best_percent(db, saved.product_id)
        ),
    )


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cart_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет позицию только владелец
    user: User = Depends(get_current_user),
) -> None:
    require_buyer(user, BUYER_ONLY)
    item = await db.scalar(
        select(CartItem).where(
            CartItem.id == item_id, CartItem.user_id == user.id
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=MISSING_ITEM
        )
    await db.delete(item)
    await db.commit()
