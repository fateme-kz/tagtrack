"""added is_roll to orders (roll switch replaces the print/finishing tab)

Revision ID: b2d4f6a8c0e1
Revises: a1c3e5f7b9d2
Create Date: 2026-11-26 23:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b2d4f6a8c0e1'
down_revision = 'a1c3e5f7b9d2'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_roll', sa.Boolean(), nullable=False,
                                      server_default=sa.true()))

    # Existing orders that already have print/finishing details are not rolls,
    # so their details stay visible after the change.
    op.execute(
        "UPDATE orders SET is_roll = 0 WHERE "
        "(fusing_type IS NOT NULL AND fusing_type <> '') OR "
        "(lamination_type IS NOT NULL AND lamination_type <> '') OR "
        "(cut_type IS NOT NULL AND cut_type <> '') OR "
        "(label_type IS NOT NULL AND label_type <> '')"
    )


def downgrade():
    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.drop_column('is_roll')
