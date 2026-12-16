"""Акции"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.catalog import _product_out, _rating_subquery
from app.api.deps import require_admin
from app.db.session import get_db
from app.models.catalog import Category, Product
from app.models.promotion import Promotion, PromotionProduct
from app.models.user import User
from app.schemas.catalog import ProductOut
from app.schemas.promotion import PromotionIn, PromotionOut, PromotionUpdate
from app.services.events import (
    clear_start_timer,
    promotion_has_started,
    remember_promotion,
)
from app.services.pricing import (
    active_promotions,
    percent_for,
    remaining_seconds,
)

router = APIRouter(prefix="/promotions", tags=["promotions"])


def _out(promotion: Promotion) -> PromotionOut:
    return PromotionOut(
        id=promotion.id,
        name=promotion.name,
        description=promotion.description,
        discount_percent=promotion.discount_percent,
        duration_seconds=promotion.duration_seconds,
        category_id=promotion.category_id,
        product_ids=[item.product_id for item in promotion.products],
        starts_at=promotion.starts_at,
        remaining_seconds=remaining_seconds(promotion),
    )


async def _promotion_or_404(promotion_id: int, db: AsyncSession) -> Promotion:
    promotion = await db.scalar(
        select(Promotion)
        .where(Promotion.id == promotion_id)
        .options(selectinload(Promotion.products))
    )
    if promotion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Акция не найдена"
        )
    return promotion


async def _check_category(category_id: int | None, db: AsyncSession) -> None:
    if category_id is None:
        return
    if await db.get(Category, category_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Категория не найдена",
        )


async def _check_products(product_ids: list[int], db: AsyncSession) -> None:
    if len(product_ids) != len(set(product_ids)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Товар в списке повторяется",
        )
    for product_id in product_ids:
        if await db.get(Product, product_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден"
            )


def _still_running(starts_at: datetime, duration_seconds: int) -> None:
    if starts_at.tzinfo is None:
        starts_at = starts_at.replace(tzinfo=timezone.utc)
    # Начало может быть в прошлом, но к моменту записи акция ещё идёт
    if starts_at + timedelta(seconds=duration_seconds) <= datetime.now(
        timezone.utc
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Акция уже закончилась",
        )


def _reject_both(category_id: int | None, product_ids: list[int]) -> None:
    if category_id is not None and product_ids:
        # У акции либо категория, либо список товаров
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="У акции либо категория, либо список товаров",
        )


def _replace_products(promotion: Promotion, product_ids: list[int]) -> None:
    promotion.products.clear()
    for product_id in product_ids:
        promotion.products.append(PromotionProduct(product_id=product_id))


@router.get("", response_model=list[PromotionOut])
async def list_promotions(
    db: AsyncSession = Depends(get_db),
) -> list[PromotionOut]:
    # Читает любой запрос
    rows = await db.scalars(
        select(Promotion)
        .options(selectinload(Promotion.products))
        .order_by(Promotion.id)
    )
    return [_out(item) for item in rows]


@router.get("/{promotion_id}", response_model=PromotionOut)
async def read_promotion(
    promotion_id: int, db: AsyncSession = Depends(get_db)
) -> PromotionOut:
    # Читает любой запрос
    return _out(await _promotion_or_404(promotion_id, db))


@router.get("/{promotion_id}/products", response_model=list[ProductOut])
async def list_promotion_products(
    promotion_id: int,
    db: AsyncSession = Depends(get_db),
) -> list[ProductOut]:
    # Читает любой запрос
    promotion = await _promotion_or_404(promotion_id, db)
    linked = [item.product_id for item in promotion.products]
    query = select(Product, _rating_subquery()).options(
        selectinload(Product.category)
    )
    if promotion.category_id is not None:
        # Товары категории, в том числе добавленные после акции
        query = query.where(Product.category_id == promotion.category_id)
    elif linked:
        query = query.where(Product.id.in_(linked))
    rows = await db.execute(query.order_by(Product.id))
    promotions = await active_promotions(db)
    return [
        _product_out(product, score, percent_for(product, promotions))
        for product, score in rows
    ]


@router.post(
    "", response_model=PromotionOut, status_code=status.HTTP_201_CREATED
)
async def create_promotion(
    body: PromotionIn,
    db: AsyncSession = Depends(get_db),
    # Создаёт только администратор
    _: User = Depends(require_admin),
) -> PromotionOut:
    await _check_category(body.category_id, db)
    await _check_products(body.product_ids, db)
    _reject_both(body.category_id, body.product_ids)
    starts_at = body.starts_at or datetime.now(timezone.utc)
    _still_running(starts_at, body.duration_seconds)
    promotion = Promotion(
        name=body.name,
        description=body.description,
        discount_percent=body.discount_percent,
        duration_seconds=body.duration_seconds,
        category_id=body.category_id,
        starts_at=starts_at,
    )
    _replace_products(promotion, body.product_ids)
    db.add(promotion)
    await db.commit()
    saved = await _promotion_or_404(promotion.id, db)
    await remember_promotion(saved, was_started=False)
    return _out(saved)


@router.patch("/{promotion_id}", response_model=PromotionOut)
async def update_promotion(
    promotion_id: int,
    body: PromotionUpdate,
    db: AsyncSession = Depends(get_db),
    # Изменяет только администратор
    _: User = Depends(require_admin),
) -> PromotionOut | Response:
    promotion = await _promotion_or_404(promotion_id, db)
    was_started = promotion_has_started(promotion)
    # Меняем только присланные поля
    changes = body.model_dump(exclude_unset=True)
    current_ids = [item.product_id for item in promotion.products]
    was_catalog = promotion.category_id is None and not current_ids
    new_category = (
        changes["category_id"]
        if "category_id" in changes
        else promotion.category_id
    )
    new_products = (
        changes["product_ids"] if "product_ids" in changes else current_ids
    )
    if new_products is None:
        new_products = []
    await _check_category(new_category, db)
    await _check_products(new_products, db)
    for field in (
        "name",
        "description",
        "discount_percent",
        "duration_seconds",
        "starts_at",
    ):
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Поле не может быть пустым",
            )
    _reject_both(new_category, new_products)
    new_starts = (
        changes["starts_at"] if "starts_at" in changes else promotion.starts_at
    )
    new_duration = (
        changes["duration_seconds"]
        if "duration_seconds" in changes
        else promotion.duration_seconds
    )
    if new_starts is not None and new_duration is not None:
        _still_running(new_starts, new_duration)
    if new_category is None and not new_products and not was_catalog:
        # Пустая акция не становится скидкой на весь каталог
        await clear_start_timer(promotion_id)
        await db.delete(promotion)
        await db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    for field in (
        "name",
        "description",
        "discount_percent",
        "duration_seconds",
        "starts_at",
        "category_id",
    ):
        if field in changes:
            setattr(promotion, field, changes[field])
    if "product_ids" in changes:
        # Список товаров заменяется целиком
        _replace_products(promotion, new_products)
    await db.commit()
    saved = await _promotion_or_404(promotion.id, db)
    await remember_promotion(saved, was_started)
    return _out(saved)


@router.delete("/{promotion_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_promotion(
    promotion_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет только администратор
    _: User = Depends(require_admin),
) -> None:
    promotion = await _promotion_or_404(promotion_id, db)
    await clear_start_timer(promotion_id)
    await db.delete(promotion)
    await db.commit()
