"""Акция"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PromotionIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1)
    discount_percent: int = Field(ge=1, le=100)
    duration_seconds: int = Field(gt=0)
    category_id: int | None = None
    product_ids: list[int] = Field(default_factory=list)
    # В запрос можно не класть, тк в базу пишется текущее время
    starts_at: datetime | None = None


class PromotionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1)
    discount_percent: int | None = Field(default=None, ge=1, le=100)
    duration_seconds: int | None = Field(default=None, gt=0)
    category_id: int | None = None
    product_ids: list[int] | None = None
    starts_at: datetime | None = None


class PromotionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    discount_percent: int
    duration_seconds: int
    category_id: int | None
    product_ids: list[int]
    starts_at: datetime
    remaining_seconds: int
