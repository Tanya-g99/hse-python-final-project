"""Импорт моделей нужен, чтобы Alembic увидел таблицы"""

from app.models.cart import CartItem
from app.models.catalog import Category, Product
from app.models.review import Review
from app.models.user import User, UserRole

__all__ = ["CartItem", "Category", "Product", "Review", "User", "UserRole"]
