"""fecha de indexacion

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-02 11:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.add_column(sa.Column('indexado_en', sa.DateTime(), nullable=True))
        batch_op.create_index(batch_op.f('ix_documents_indexado_en'), ['indexado_en'], unique=False)

    # De los que ya estaban indexados no se guardo cuando: la mejor
    # aproximacion es su fecha de alta, que la indexacion sigue en minutos.
    op.execute("UPDATE documents SET indexado_en = created_at WHERE state = 'indexado'")


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_documents_indexado_en'))
        batch_op.drop_column('indexado_en')
