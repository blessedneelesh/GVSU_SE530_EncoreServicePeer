"""Add ratings table for per-user half-star event ratings

Revision ID: c4d9e7a23b01
Revises: b8f2a9c41e12
Create Date: 2026-12-09 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d9e7a23b01'
down_revision: Union[str, None] = 'b8f2a9c41e12'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ratings',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('concert_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('rating', sa.Numeric(precision=2, scale=1), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            'rating >= 0 AND rating <= 5 AND (rating * 2) = FLOOR(rating * 2)',
            name='chk_rating_half_step',
        ),
        sa.ForeignKeyConstraint(['concert_id'], ['concerts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('concert_id', 'user_id', name='uq_ratings_concert_user'),
    )
    op.create_index(op.f('ix_ratings_concert_id'), 'ratings', ['concert_id'], unique=False)
    op.create_index(op.f('ix_ratings_user_id'), 'ratings', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_ratings_user_id'), table_name='ratings')
    op.drop_index(op.f('ix_ratings_concert_id'), table_name='ratings')
    op.drop_table('ratings')
