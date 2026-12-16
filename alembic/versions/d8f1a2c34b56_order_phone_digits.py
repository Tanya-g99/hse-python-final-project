"""order phone digits

Revision ID: d8f1a2c34b56
Revises: c7e2a9b14d58
Create Date: 2026-12-18 23:15:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "d8f1a2c34b56"
down_revision: Union[str, Sequence[str], None] = "c7e2a9b14d58"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PHONE_CHECK = (
    "length(phone) = 12 AND "
    "phone GLOB '+7[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]'"
)


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("check_orders_phone", type_="check")
        batch.create_check_constraint("check_orders_phone", PHONE_CHECK)


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("check_orders_phone", type_="check")
        batch.create_check_constraint(
            "check_orders_phone",
            "length(phone) = 12 AND phone GLOB '+7[0-9]*'",
        )
