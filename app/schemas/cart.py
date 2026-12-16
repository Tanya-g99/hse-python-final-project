"""Корзина"""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CartIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1)


class CartUpdate(BaseModel):
    quantity: int = Field(ge=1)


class CartItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    name: str
    price: Decimal
    quantity: int
    line_sum: Decimal


class CartPage(BaseModel):
    items: list[CartItemOut]
    total: int
    page: int
    size: int
    sum: Decimal
