"""Add per-concert max_seats_per_user and relax reservation seats cap

Revision ID: b8f2a9c41e12
Revises: 7a4ec57e1669
Create Date: 2026-11-23 20:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8f2a9c41e12'
down_revision: Union[str, None] = '7a4ec57e1669'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'concerts',
        sa.Column('max_seats_per_user', sa.Integer(), server_default=sa.text('4'), nullable=False),
    )
    op.execute(
        'UPDATE concerts SET max_seats_per_user = capacity WHERE max_seats_per_user > capacity'
    )
    op.create_check_constraint(
        'chk_max_seats_per_user',
        'concerts',
        'max_seats_per_user > 0 AND max_seats_per_user <= capacity',
    )
    op.drop_constraint('chk_seats_limit', 'reservations', type_='check')
    op.create_check_constraint('chk_seats_limit', 'reservations', 'seats > 0')


def downgrade() -> None:
    op.drop_constraint('chk_seats_limit', 'reservations', type_='check')
    op.create_check_constraint('chk_seats_limit', 'reservations', 'seats > 0 AND seats <= 4')
    op.drop_constraint('chk_max_seats_per_user', 'concerts', type_='check')
    op.drop_column('concerts', 'max_seats_per_user')
