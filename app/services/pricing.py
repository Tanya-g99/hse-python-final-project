"""Цена со скидкой по действующим акциям"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.time import as_utc
from app.models.catalog import Product
from app.models.promotion import Promotion, PromotionProduct


def _is_active(promotion: Promotion, now: datetime) -> bool:
    # До starts_at скидка не действует
    start = as_utc(promotion.starts_at)
    end = start + timedelta(seconds=promotion.duration_seconds)
    return start <= now < end


def _covers(promotion: Promotion, product: Product) -> bool:
    linked = {item.product_id for item in promotion.products}
    # Каталог: нет категории и нет списка
    if promotion.category_id is None and not linked:
        return True
    # Категория: список пуст, товар сейчас в этой категории
    if promotion.category_id is not None and not linked:
        return promotion.category_id == product.category_id
    # Группа товаров
    if promotion.category_id is None and linked:
        return product.id in linked
    return False


def remaining_seconds(
    promotion: Promotion, now: datetime | None = None
) -> int:
    now = now or datetime.now(timezone.utc)
    end = as_utc(promotion.starts_at) + timedelta(
        seconds=promotion.duration_seconds
    )
    left = int((end - now).total_seconds())
    if left < 0:
        return 0
    return left


async def active_promotions(db: AsyncSession) -> list[Promotion]:
    now = datetime.now(timezone.utc)
    rows = await db.scalars(
        select(Promotion).options(selectinload(Promotion.products))
    )
    return [promotion for promotion in rows if _is_active(promotion, now)]


def percent_for(product: Product, promotions: list[Promotion]) -> int:
    # Берётся больший процент
    percent = 0
    for promotion in promotions:
        if (
            _covers(promotion, product)
            and promotion.discount_percent > percent
        ):
            percent = promotion.discount_percent
    return percent


async def best_percent(db: AsyncSession, product_id: int) -> int:
    product = await db.get(Product, product_id)
    if product is None:
        return 0
    return percent_for(product, await active_promotions(db))


async def drop_promotions_without_products(
    db: AsyncSession, product_id: int
) -> None:
    # Если товар был последним в группе, удаляется и акция
    query = (
        select(Promotion)
        .join(PromotionProduct, PromotionProduct.promotion_id == Promotion.id)
        .where(
            Promotion.category_id.is_(None),
            PromotionProduct.product_id == product_id,
        )
    )
    rows = list(await db.scalars(query))
    for promotion in rows:
        count = await db.scalar(
            select(func.count())
            .select_from(PromotionProduct)
            .where(PromotionProduct.promotion_id == promotion.id)
        )
        if count == 1:
            await db.delete(promotion)


def _larger(left, right):
    return case((left >= right, left), else_=right)


def sale_percent_column(promotions: list[Promotion]):
    catalog = 0
    by_category: dict[int, int] = {}
    by_product: dict[int, int] = {}
    for promotion in promotions:
        linked = [item.product_id for item in promotion.products]
        if promotion.category_id is None and not linked:
            catalog = max(catalog, promotion.discount_percent)
        elif promotion.category_id is not None and not linked:
            current = by_category.get(promotion.category_id, 0)
            by_category[promotion.category_id] = max(
                current, promotion.discount_percent
            )
        elif promotion.category_id is None and linked:
            for product_id in linked:
                current = by_product.get(product_id, 0)
                by_product[product_id] = max(
                    current, promotion.discount_percent
                )
    percent = literal(catalog)
    if by_category:
        percent = _larger(
            percent,
            case(
                *[
                    (Product.category_id == category_id, value)
                    for category_id, value in by_category.items()
                ],
                else_=0,
            ),
        )
    if by_product:
        grouped: dict[int, list[int]] = {}
        for product_id, value in by_product.items():
            grouped.setdefault(value, []).append(product_id)
        percent = _larger(
            percent,
            case(
                *[
                    (Product.id.in_(ids), value)
                    for value, ids in grouped.items()
                ],
                else_=0,
            ),
        )
    return percent


def sale_price_column(promotions: list[Promotion], percent=None):
    # Диапазон и сортировка каталога считаются по этой цене
    if percent is None:
        percent = sale_percent_column(promotions)
    return func.round(Product.price * (100 - percent) / literal(100.0), 2)


def sale_price(price: Decimal, percent: int) -> Decimal:
    value = price * (100 - percent) / Decimal(100)
    return value.quantize(Decimal("0.01"))
