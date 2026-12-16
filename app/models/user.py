"""Покупатель или администратор. Пароль в базе хранится хешем"""

from datetime import datetime
from enum import Enum

from sqlalchemy import CheckConstraint, DateTime
from sqlalchemy import Enum as SqlEnum
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class UserRole(str, Enum):
    ADMIN = "admin"
    USER = "user"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'user')", name="check_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    login: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # Адрес почты, по которому сервис писем нашёл бы покупателя
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        # В базе значения admin и user, не имена констант ADMIN и USER
        SqlEnum(
            UserRole,
            native_enum=False,
            length=20,
            create_constraint=False,
            values_callable=lambda roles: [item.value for item in roles],
        ),
        nullable=False,
    )
    # Один действующий refresh-токен. В базе его хеш, не сама строка
    refresh_token_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True
    )
    refresh_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    reviews: Mapped[list["Review"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    cart_items: Mapped[list["CartItem"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="user")
    views: Mapped[list["ProductView"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
