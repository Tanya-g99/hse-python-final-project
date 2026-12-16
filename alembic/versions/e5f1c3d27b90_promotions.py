"""promotions

Revision ID: e5f1c3d27b90
Revises: d4e9b2c18a05
Create Date: 2026-12-16 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f1c3d27b90"
down_revision: Union[str, Sequence[str], None] = "d4e9b2c18a05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "promotions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("discount_percent", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "discount_percent >= 1 AND discount_percent <= 100",
            name="check_promotions_percent",
        ),
        sa.CheckConstraint("duration_seconds > 0", name="check_promotions_duration"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_promotions_category_id"), "promotions", ["category_id"], unique=False)
    op.create_table(
        "promotion_products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("promotion_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["promotion_id"], ["promotions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("promotion_id", "product_id", name="unique_promotion_product"),
    )
    op.create_index(
        op.f("ix_promotion_products_product_id"),
        "promotion_products",
        ["product_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_promotion_products_promotion_id"),
        "promotion_products",
        ["promotion_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_promotion_products_promotion_id"), table_name="promotion_products")
    op.drop_index(op.f("ix_promotion_products_product_id"), table_name="promotion_products")
    op.drop_table("promotion_products")
    op.drop_index(op.f("ix_promotions_category_id"), table_name="promotions")
    op.drop_table("promotions")
