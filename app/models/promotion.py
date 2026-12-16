"""Акция и товары в ней"""

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Promotion(Base):
    __tablename__ = "promotions"
    __table_args__ = (
        CheckConstraint(
            "discount_percent >= 1 AND discount_percent <= 100",
            name="check_promotions_percent",
        ),
        CheckConstraint(
            "duration_seconds > 0", name="check_promotions_duration"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Пустой category_id: акция без категории
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    discount_percent: Mapped[int] = mapped_column(nullable=False)
    duration_seconds: Mapped[int] = mapped_column(nullable=False)
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    category: Mapped["Category | None"] = relationship(
        back_populates="promotions"
    )
    products: Mapped[list["PromotionProduct"]] = relationship(
        back_populates="promotion",
        cascade="all, delete-orphan",
    )


class PromotionProduct(Base):
    __tablename__ = "promotion_products"
    __table_args__ = (
        # Один товар в одной акции не повторяется
        UniqueConstraint(
            "promotion_id", "product_id", name="unique_promotion_product"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    promotion_id: Mapped[int] = mapped_column(
        ForeignKey("promotions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    promotion: Mapped[Promotion] = relationship(back_populates="products")
    product: Mapped["Product"] = relationship(
        back_populates="promotion_products"
    )
