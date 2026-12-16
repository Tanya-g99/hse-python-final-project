"""Отзыв"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ReviewIn(BaseModel):
    # Либо нет текста, либо хотя бы один символ
    text: str | None = Field(default=None, min_length=1)
    rating: int = Field(ge=1, le=5)


class ReviewUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1)
    rating: int | None = Field(default=None, ge=1, le=5)


class ReviewAllowed(BaseModel):
    allowed: bool


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    product_id: int
    first_name: str
    last_name: str
    text: str | None
    rating: int
    created_at: datetime
