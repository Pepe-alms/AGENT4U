"""registro de recuperaciones

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'consultas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversacion_id', sa.Integer(), nullable=True),
        sa.Column('fecha', sa.DateTime(), nullable=False),
        sa.Column('contexto_pobre', sa.Boolean(), nullable=False),
        sa.Column('reescrituras', sa.Integer(), nullable=False),
        sa.Column('fragmentos', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_consultas_fecha', 'consultas', ['fecha'], unique=False)
    op.create_table(
        'recuperaciones',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('consulta_id', sa.Integer(), nullable=False),
        sa.Column('documento_id', sa.Integer(), nullable=True),
        sa.Column('nombre_documento', sa.String(length=512), nullable=False),
        sa.Column('posicion', sa.Integer(), nullable=False),
        sa.Column('score', sa.Float(), nullable=True),
        sa.Column('conversacion_id', sa.Integer(), nullable=True),
        sa.Column('fecha', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['consulta_id'], ['consultas.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_recuperaciones_fecha', 'recuperaciones', ['fecha'], unique=False)
    op.create_index('ix_recuperaciones_documento_fecha', 'recuperaciones', ['documento_id', 'fecha'], unique=False)
    op.create_index('ix_recuperaciones_consulta', 'recuperaciones', ['consulta_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_recuperaciones_consulta', table_name='recuperaciones')
    op.drop_index('ix_recuperaciones_documento_fecha', table_name='recuperaciones')
    op.drop_index('ix_recuperaciones_fecha', table_name='recuperaciones')
    op.drop_table('recuperaciones')
    op.drop_index('ix_consultas_fecha', table_name='consultas')
    op.drop_table('consultas')
