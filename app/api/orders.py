"""Заказы"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.catalog import Product
from app.models.order import Order, OrderItem
from app.models.user import User, UserRole
from app.schemas.order import OrderIn, OrderItemOut, OrderOut, OrderPage
from app.services.events import publish_event
from app.services.pricing import active_promotions, percent_for, sale_price

router = APIRouter(prefix="/orders", tags=["orders"])


def _buyer(user: User) -> None:
    if user.role != UserRole.USER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Заказ только у покупателя")


def _order_out(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        phone=order.phone,
        address=order.address,
        created_at=order.created_at,
        items=[
            OrderItemOut(
                id=item.id,
                product_id=item.product_id,
                name=item.product.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
            )
            for item in order.items
        ],
    )


@router.get("", response_model=OrderPage)
async def list_orders(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    # Читает только свои заказы
    user: User = Depends(get_current_user),
) -> OrderPage:
    _buyer(user)
    query = select(Order).where(Order.user_id == user.id)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.scalars(
        query.options(selectinload(Order.items).selectinload(OrderItem.product))
        .order_by(Order.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return OrderPage(
        items=[_order_out(item) for item in rows],
        total=total or 0,
        page=page,
        size=size,
    )


@router.get("/{order_id}", response_model=OrderOut)
async def read_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    # Читает только свой заказ
    user: User = Depends(get_current_user),
) -> OrderOut:
    _buyer(user)
    order = await db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user.id)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заказ не найден")
    return _order_out(order)


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_order(
    body: OrderIn,
    db: AsyncSession = Depends(get_db),
    # Оформляет только покупатель
    user: User = Depends(get_current_user),
) -> OrderOut:
    _buyer(user)
    # Покупатель оформляет заказ из своей корзины
    rows = list(
        await db.scalars(
            select(CartItem)
            .where(CartItem.user_id == user.id)
            .options(selectinload(CartItem.product))
        )
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Корзина пуста")
    for item in rows:
        product_id = item.product_id
        quantity = item.quantity
        # Остаток уменьшается, только если его ещё хватает
        result = await db.execute(
            update(Product)
            .where(
                Product.id == product_id,
                Product.stock_quantity.is_not(None),
                Product.stock_quantity >= quantity,
            )
            .values(stock_quantity=Product.stock_quantity - quantity)
        )
        if result.rowcount == 1:
            continue
        await db.rollback()
        product = await db.get(Product, product_id)
        if product is None or product.stock_quantity is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Товар снят с продажи")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Не хватает товара")

    order = Order(user_id=user.id, phone=body.phone, address=body.address)
    db.add(order)
    await db.flush()
    promotions = await active_promotions(db)
    for item in rows:
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=sale_price(
                    item.product.price,
                    percent_for(item.product, promotions),
                ),
            )
        )
        await db.delete(item)
    await db.commit()
    await publish_event("order_created", {"order_id": order.id})

    saved = await db.scalar(
        select(Order)
        .where(Order.id == order.id)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
    )
    return _order_out(saved)
