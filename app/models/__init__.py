"""Импорт моделей нужен, чтобы Alembic увидел таблицы"""

from app.models.catalog import Category, Product
from app.models.review import Review
from app.models.user import User, UserRole

__all__ = ["Category", "Product", "Review", "User", "UserRole"]
