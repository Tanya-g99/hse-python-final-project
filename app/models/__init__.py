"""Импорт моделей нужен, чтобы Alembic увидел таблицы"""

from app.models.cart import CartItem
from app.models.catalog import Category, Product
from app.models.order import Order, OrderItem
from app.models.promotion import Promotion, PromotionProduct
from app.models.review import Review
from app.models.user import User, UserRole

__all__ = [
    "CartItem",
    "Category",
    "Order",
    "OrderItem",
    "Product",
    "Promotion",
    "PromotionProduct",
    "Review",
    "User",
    "UserRole",
]
