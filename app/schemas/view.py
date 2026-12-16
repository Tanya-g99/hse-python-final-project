"""Просмотр товара"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ProductViewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    name: str
    viewed_at: datetime
