"""Заказ"""

import re
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# +7 или 8, код из трёх цифр, дальше номер. Скобки и дефисы можно, пробелы нельзя
PHONE_PATTERN = r"^(?:\+7|8)(?:\(\d{3}\)|\d{3})\d{3}(?:-\d{2}-\d{2}|\d{4})$"


class OrderIn(BaseModel):
    phone: str = Field(pattern=PHONE_PATTERN)
    address: str = Field(min_length=1, max_length=500)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        # В базе номер в одном виде: +7 и цифры
        cleaned = re.sub(r"[\-()]", "", value)
        if cleaned.startswith("8"):
            cleaned = "+7" + cleaned[1:]
        return cleaned


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int | None
    name: str
    quantity: int
    unit_price: Decimal


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    phone: str
    address: str
    created_at: datetime
    items: list[OrderItemOut]


class OrderPage(BaseModel):
    items: list[OrderOut]
    total: int
    page: int
    size: int
