"""added sizing (has_sizing column and order_sizes table) to orders

Revision ID: a1c3e5f7b9d2
Revises: add_row_number_to_invoice_drafts
Create Date: 2026-11-26 22:50:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a1c3e5f7b9d2'
down_revision = 'add_row_number_to_invoice_drafts'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.add_column(sa.Column('has_sizing', sa.Boolean(), nullable=False,
                                      server_default=sa.false()))

    op.create_table(
        'order_sizes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('size_label', sa.String(length=100), nullable=True),
        sa.Column('quantity', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('order_sizes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_order_sizes_order_id'), ['order_id'], unique=False)


def downgrade():
    with op.batch_alter_table('order_sizes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_order_sizes_order_id'))
    op.drop_table('order_sizes')

    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.drop_column('has_sizing')
