"""005_multi_session_and_demo_flag

Revision ID: 005_multi_session_and_demo_flag
Revises: 004_qr_only_verification_mode
Create Date: 2026-11-27 17:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '005_multi_session_and_demo_flag'
down_revision: Union[str, None] = '004_qr_only_verification_mode'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Allow multiple closed historical attendance sessions per lesson,
    # while enforcing at most ONE OPEN session per lesson via partial unique index.
    op.drop_constraint('uq_attendance_session_lesson', 'attendance_sessions', type_='unique')
    op.drop_index('ix_attendance_sessions_lesson_id', table_name='attendance_sessions')
    op.create_index('ix_attendance_sessions_lesson_id', 'attendance_sessions', ['lesson_id'], unique=False)
    op.create_index(
        'ix_one_open_attendance_session_per_lesson',
        'attendance_sessions',
        ['lesson_id'],
        unique=True,
        postgresql_where=sa.text("status = 'OPEN'"),
    )

    # 2. Mark synthetic demo student accounts separately from real/seeded users.
    op.add_column(
        'users',
        sa.Column('is_synthetic_demo', sa.Boolean(), nullable=False, server_default=sa.text('false')),
    )


def downgrade() -> None:
    op.drop_column('users', 'is_synthetic_demo')
    op.drop_index('ix_one_open_attendance_session_per_lesson', table_name='attendance_sessions')
    op.drop_index('ix_attendance_sessions_lesson_id', table_name='attendance_sessions')
    op.create_index('ix_attendance_sessions_lesson_id', 'attendance_sessions', ['lesson_id'], unique=True)
    op.create_unique_constraint('uq_attendance_session_lesson', 'attendance_sessions', ['lesson_id'])
