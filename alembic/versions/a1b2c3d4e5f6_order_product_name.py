"""order product name

Revision ID: a1b2c3d4e5f6
Revises: d8f1a2c34b56
Create Date: 2026-12-16 23:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "d8f1a2c34b56"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE products SET stock_quantity = 0 WHERE stock_quantity IS NULL")
    with op.batch_alter_table("products") as batch:
        batch.alter_column("stock_quantity", existing_type=sa.Integer(), nullable=False)
    op.add_column("order_items", sa.Column("product_name", sa.String(length=255), nullable=True))
    op.execute(
        """
        UPDATE order_items
        SET product_name = (
            SELECT products.name FROM products WHERE products.id = order_items.product_id
        )
        """
    )
    op.execute("UPDATE order_items SET product_name = '' WHERE product_name IS NULL")
    op.execute(
        """
        CREATE TABLE order_items_new (
            id INTEGER NOT NULL,
            order_id INTEGER NOT NULL,
            product_id INTEGER,
            product_name VARCHAR(255) NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price NUMERIC(12, 2) NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL,
            CONSTRAINT check_order_items_quantity CHECK (quantity > 0),
            CONSTRAINT check_order_items_price CHECK (unit_price >= 0)
        )
        """
    )
    op.execute(
        """
        INSERT INTO order_items_new (id, order_id, product_id, product_name, quantity, unit_price)
        SELECT id, order_id, product_id, product_name, quantity, unit_price FROM order_items
        """
    )
    op.execute("DROP TABLE order_items")
    op.execute("ALTER TABLE order_items_new RENAME TO order_items")
    op.execute("CREATE INDEX ix_order_items_order_id ON order_items (order_id)")
    op.execute("CREATE INDEX ix_order_items_product_id ON order_items (product_id)")


def downgrade() -> None:
    op.execute("DELETE FROM order_items WHERE product_id IS NULL")
    op.execute(
        """
        CREATE TABLE order_items_old (
            id INTEGER NOT NULL,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price NUMERIC(12, 2) NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT,
            CONSTRAINT check_order_items_quantity CHECK (quantity > 0),
            CONSTRAINT check_order_items_price CHECK (unit_price >= 0)
        )
        """
    )
    op.execute(
        """
        INSERT INTO order_items_old (id, order_id, product_id, quantity, unit_price)
        SELECT id, order_id, product_id, quantity, unit_price FROM order_items
        """
    )
    op.execute("DROP TABLE order_items")
    op.execute("ALTER TABLE order_items_old RENAME TO order_items")
    op.execute("CREATE INDEX ix_order_items_order_id ON order_items (order_id)")
    op.execute("CREATE INDEX ix_order_items_product_id ON order_items (product_id)")
    with op.batch_alter_table("products") as batch:
        batch.alter_column("stock_quantity", existing_type=sa.Integer(), nullable=True)
