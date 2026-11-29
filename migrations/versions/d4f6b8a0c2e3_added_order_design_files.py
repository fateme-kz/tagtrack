"""added order_design_files (corel files and texture table files)

The table is only created when it does not exist yet, because the app's
db.create_all() may already have created it on startup.

Revision ID: d4f6b8a0c2e3
Revises: c3e5a7b9d1f2
Create Date: 2026-11-28 21:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd4f6b8a0c2e3'
down_revision = 'c3e5a7b9d1f2'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table('order_design_files'):
        return

    op.create_table(
        'order_design_files',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('row_index', sa.Integer(), nullable=True),
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('original_filename', sa.String(length=255), nullable=False),
        sa.Column('file_path', sa.String(length=512), nullable=False),
        sa.Column('file_size', sa.Integer(), nullable=False),
        sa.Column('mime_type', sa.String(length=100), nullable=False),
        sa.Column('uploaded_by', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id']),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('order_design_files', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_order_design_files_order_id'), ['order_id'], unique=False)


def downgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('order_design_files'):
        return
    with op.batch_alter_table('order_design_files', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_order_design_files_order_id'))
    op.drop_table('order_design_files')
