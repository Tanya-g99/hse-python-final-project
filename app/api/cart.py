"""Корзина"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.catalog import Product
from app.models.user import User, UserRole
from app.schemas.cart import CartIn, CartItemOut, CartPage, CartUpdate
from app.services.pricing import active_promotions, best_percent, percent_for, sale_price

router = APIRouter(prefix="/cart", tags=["cart"])


def _buyer(user: User) -> None:
    if user.role != UserRole.USER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Корзина только у покупателя")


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
    _buyer(user)
    query = _query(user.id, category_id)
    # Сумма по всему отбору, не по одной странице
    rows = list(
        await db.scalars(
            query.options(selectinload(CartItem.product)).order_by(CartItem.id)
        )
    )
    promotions = await active_promotions(db)
    cart_sum = Decimal("0.00")
    priced = []
    for item in rows:
        unit_price = sale_price(item.product.price, percent_for(item.product, promotions))
        cart_sum += unit_price * item.quantity
        priced.append((item, unit_price))
    start = (page - 1) * size
    lines = [_line(item, unit_price) for item, unit_price in priced[start:start + size]]
    return CartPage(
        items=lines,
        total=len(rows),
        page=page,
        size=size,
        sum=cart_sum,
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
    # Снятый товар в корзину не кладётся
    if product.stock_quantity is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Товар снят с продажи")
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
    return _line(saved, sale_price(saved.product.price, await best_percent(db, saved.product_id)))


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
    return _line(saved, sale_price(saved.product.price, await best_percent(db, saved.product_id)))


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
