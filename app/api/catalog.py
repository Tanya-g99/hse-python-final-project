"""Категории и товары"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, nulls_last, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_optional_user, require_admin
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.catalog import Category, Product
from app.models.order import OrderItem
from app.models.review import Review
from app.models.user import User, UserRole
from app.schemas.catalog import (
    CategoryIn,
    CategoryOut,
    CategoryPage,
    CategoryUpdate,
    ProductIn,
    ProductOut,
    ProductPage,
    ProductUpdate,
    SortDirection,
    SortField,
)
from app.api.views import remember_view
from app.services.pricing import (
    active_promotions,
    best_percent,
    drop_promotions_without_products,
    percent_for,
    sale_percent_column,
    sale_price_column,
)

router = APIRouter(tags=["catalog"])


def _rating_value(value) -> float | None:
    if value is None:
        return None
    return round(float(value), 2)


def _product_out(product: Product, rating, percent: int) -> ProductOut:
    return ProductOut(
        id=product.id,
        category_id=product.category_id,
        category_name=product.category.name,
        name=product.name,
        description=product.description,
        price=product.price,
        stock_quantity=product.stock_quantity,
        rating=_rating_value(rating),
        discount_percent=percent,
    )


def _rating_subquery():
    # Среднее по отзывам этого товара. В таблице products такого поля нет
    return (
        select(func.avg(Review.rating))
        .where(Review.product_id == Product.id)
        .correlate(Product)
        .scalar_subquery()
    )


async def _product_rating(product_id: int, db: AsyncSession):
    return await db.scalar(select(func.avg(Review.rating)).where(Review.product_id == product_id))


async def _category_or_404(category_id: int, db: AsyncSession) -> Category:
    category = await db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Категория не найдена")
    return category


async def _product_or_404(product_id: int, db: AsyncSession) -> Product:
    product = await db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(selectinload(Product.category))
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
    return product


@router.get("/categories", response_model=CategoryPage)
async def list_categories(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> CategoryPage:
    total = await db.scalar(select(func.count()).select_from(Category))
    rows = await db.scalars(
        select(Category).order_by(Category.id).offset((page - 1) * size).limit(size)
    )
    return CategoryPage(items=list(rows), total=total or 0, page=page, size=size)


@router.get("/categories/{category_id}", response_model=CategoryOut)
async def read_category(category_id: int, db: AsyncSession = Depends(get_db)) -> Category:
    return await _category_or_404(category_id, db)


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryIn,
    db: AsyncSession = Depends(get_db),
    # Создаёт только администратор
    _: User = Depends(require_admin),
) -> Category:
    exists = await db.scalar(select(Category).where(Category.name == body.name))
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Категория уже есть")
    category = Category(name=body.name)
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int,
    body: CategoryUpdate,
    db: AsyncSession = Depends(get_db),
    # Изменяет только администратор
    _: User = Depends(require_admin),
) -> Category:
    category = await _category_or_404(category_id, db)
    # Меняем только присланные поля
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        taken = await db.scalar(
            select(Category).where(Category.name == changes["name"], Category.id != category.id)
        )
        if taken is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Категория уже есть")
        category.name = changes["name"]
    await db.commit()
    await db.refresh(category)
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет только администратор
    _: User = Depends(require_admin),
) -> None:
    category = await _category_or_404(category_id, db)
    await db.delete(category)
    try:
        await db.commit()
    except IntegrityError:
        # В категории ещё есть товары
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="В категории есть товары",
        ) from None


@router.get("/products", response_model=ProductPage)
async def list_products(
    category_id: int | None = None,
    price_min: Decimal | None = Query(default=None, gt=0),
    price_max: Decimal | None = Query(default=None, gt=0),
    rating_min: float | None = Query(default=None, ge=1, le=5),
    sort: SortField | None = None,
    direction: SortDirection = SortDirection.ASC,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ProductPage:
    promotions = await active_promotions(db)
    percent = sale_percent_column(promotions)
    sale = sale_price_column(promotions, percent)
    filters = []
    # Снятые товары в списке читает только администратор
    if user is None or user.role != UserRole.ADMIN:
        filters.append(Product.stock_quantity.is_not(None))
    if category_id is not None:
        filters.append(Product.category_id == category_id)
    if price_min is not None or price_max is not None:
        # Диапазон цены считается уже со скидкой
        if price_min is not None:
            filters.append(sale >= price_min)
        if price_max is not None:
            filters.append(sale <= price_max)
    rating = _rating_subquery()
    if rating_min is not None:
        # Без отзывов среднее пустое, такой товар в фильтр не попадает
        filters.append(rating >= rating_min)
    total = await db.scalar(select(func.count()).select_from(Product).where(*filters))
    # Сначала товар в наличии, затем нулевой остаток, снятый товар в конце
    availability = case(
        (Product.stock_quantity.is_(None), 2),
        (Product.stock_quantity > 0, 0),
        else_=1,
    )
    if sort is None:
        order = [availability, Product.id]
    elif sort == SortField.PRICE:
        column = sale.asc() if direction == SortDirection.ASC else sale.desc()
        order = [availability, column, Product.id]
    elif sort == SortField.DISCOUNT:
        column = percent.asc() if direction == SortDirection.ASC else percent.desc()
        order = [availability, column, Product.id]
    else:
        # Без отзывов среднее пустое, такие товары в конце своей группы
        column = rating.asc() if direction == SortDirection.ASC else rating.desc()
        order = [availability, nulls_last(column), Product.id]
    rows = await db.execute(
        select(Product, rating)
        .where(*filters)
        .options(selectinload(Product.category))
        .order_by(*order)
        .offset((page - 1) * size)
        .limit(size)
    )
    items = []
    for product, score in rows:
        items.append(_product_out(product, score, percent_for(product, promotions)))
    return ProductPage(
        items=items,
        total=total or 0,
        page=page,
        size=size,
    )


@router.get("/products/{product_id}", response_model=ProductOut)
async def read_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ProductOut:
    product = await _product_or_404(product_id, db)
    # Карточку снятого товара читает только администратор
    if product.stock_quantity is None and (user is None or user.role != UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
    if user is not None and user.role == UserRole.USER:
        # Покупатель открывает карточку, просмотр пишется в историю
        await remember_view(db, user.id, product.id)
        product = await _product_or_404(product_id, db)
    return _product_out(
        product,
        await _product_rating(product.id, db),
        await best_percent(db, product.id),
    )


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    body: ProductIn,
    db: AsyncSession = Depends(get_db),
    # Создаёт только администратор
    _: User = Depends(require_admin),
) -> ProductOut:
    await _category_or_404(body.category_id, db)
    product = Product(**body.model_dump())
    db.add(product)
    await db.commit()
    created = await _product_or_404(product.id, db)
    return _product_out(
        created,
        await _product_rating(created.id, db),
        await best_percent(db, created.id),
    )


@router.patch("/products/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: int,
    body: ProductUpdate,
    db: AsyncSession = Depends(get_db),
    # Изменяет только администратор
    _: User = Depends(require_admin),
) -> ProductOut:
    product = await _product_or_404(product_id, db)
    # Меняем только присланные поля
    changes = body.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _category_or_404(changes["category_id"], db)
    # Пустой остаток в изменении не записывается
    if "stock_quantity" in changes and changes["stock_quantity"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Поле не может быть пустым",
        )
    for field, value in changes.items():
        setattr(product, field, value)
    await db.commit()
    updated = await _product_or_404(product.id, db)
    return _product_out(
        updated,
        await _product_rating(updated.id, db),
        await best_percent(db, updated.id),
    )


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    # Удаляет только администратор
    _: User = Depends(require_admin),
) -> None:
    product = await _product_or_404(product_id, db)
    await drop_promotions_without_products(db, product.id)
    ordered = await db.scalar(
        select(func.count()).select_from(OrderItem).where(OrderItem.product_id == product.id)
    )
    if ordered:
        # Товар есть в заказе: строка остаётся, остаток пустой
        cart_rows = list(
            await db.scalars(select(CartItem).where(CartItem.product_id == product.id))
        )
        for item in cart_rows:
            await db.delete(item)
        product.stock_quantity = None
        await db.commit()
        return
    await db.delete(product)
    await db.commit()
