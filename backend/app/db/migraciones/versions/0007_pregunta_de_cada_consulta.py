"""pregunta de cada consulta

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04 11:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('consultas', schema=None) as batch_op:
        batch_op.add_column(sa.Column('pregunta', sa.Text(), nullable=True))

    # Las consultas ya registradas: su pregunta es el ultimo mensaje del
    # usuario en esa conversacion anterior a la consulta (se guarda antes de
    # arrancar el grafo). Si la conversacion ya no existe, queda null.
    op.execute("""
        UPDATE consultas SET pregunta = (
            SELECT m.contenido FROM mensajes m
            WHERE m.conversacion_id = consultas.conversacion_id
              AND m.rol = 'user' AND m.creado_en <= consultas.fecha
            ORDER BY m.creado_en DESC, m.id DESC LIMIT 1
        )
    """)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('consultas', schema=None) as batch_op:
        batch_op.drop_column('pregunta')
