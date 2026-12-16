"""product stock nullable

Revision ID: c7e2a9b14d58
Revises: a8c4f6b50e23
Create Date: 2026-12-16 22:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7e2a9b14d58"
down_revision: Union[str, Sequence[str], None] = "a8c4f6b50e23"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.alter_column("stock_quantity", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.execute("UPDATE products SET stock_quantity = 0 WHERE stock_quantity IS NULL")
    with op.batch_alter_table("products") as batch:
        batch.alter_column("stock_quantity", existing_type=sa.Integer(), nullable=False)
