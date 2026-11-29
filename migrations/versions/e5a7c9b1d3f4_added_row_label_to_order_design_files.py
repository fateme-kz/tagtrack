"""added row_label to order_design_files

Revision ID: e5a7c9b1d3f4
Revises: d4f6b8a0c2e3
Create Date: 2026-11-30 01:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e5a7c9b1d3f4'
down_revision = 'd4f6b8a0c2e3'
branch_labels = None
depends_on = None


def _has_column():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('order_design_files'):
        return None
    return any(c['name'] == 'row_label' for c in inspector.get_columns('order_design_files'))


def upgrade():
    # Idempotent: db.create_all() may already have created the column.
    if _has_column() is False:
        with op.batch_alter_table('order_design_files', schema=None) as batch_op:
            batch_op.add_column(sa.Column('row_label', sa.String(length=100), nullable=True))


def downgrade():
    if _has_column():
        with op.batch_alter_table('order_design_files', schema=None) as batch_op:
            batch_op.drop_column('row_label')
