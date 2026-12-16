"""Категория и товар"""

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class SortField(str, Enum):
    PRICE = "price"
    DISCOUNT = "discount"
    RATING = "rating"


class SortDirection(str, Enum):
    ASC = "asc"
    DESC = "desc"


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ProductIn(BaseModel):
    category_id: int
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    stock_quantity: int = Field(ge=0, default=0)


class ProductUpdate(BaseModel):
    category_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1)
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    stock_quantity: int | None = Field(default=None, ge=0)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    category_name: str
    name: str
    description: str
    price: Decimal
    # Пусто, если товар снят с продажи
    stock_quantity: int | None
    # Пусто, если отзывов ещё нет
    rating: float | None
    # 0, если действующей акции нет
    discount_percent: int


class CategoryPage(BaseModel):
    items: list[CategoryOut]
    total: int
    page: int
    size: int


class ProductPage(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    size: int
