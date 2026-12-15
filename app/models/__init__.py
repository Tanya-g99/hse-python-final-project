"""Импорт моделей нужен, чтобы Alembic увидел таблицы"""

from app.models.user import User, UserRole

__all__ = ["User", "UserRole"]
