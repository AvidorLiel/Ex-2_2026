"""006_group2_notifications_and_presence

Revision ID: 006_group2_notifications_and_presence
Revises: 005_multi_session_and_demo_flag
Create Date: 2026-11-29 03:58:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '006_group2_notif_presence'
down_revision: Union[str, None] = '005_multi_session_and_demo_flag'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Finding 12: Concurrency-safe once-per-GPS-round notification gate
    op.add_column(
        'attendance_rounds',
        sa.Column('gps_failure_notified', sa.Boolean(), nullable=False, server_default=sa.text('false')),
    )

    # Finding 14: Session-level presence checks toggle, 5-15 min configurable interval, and Demo 60s mode
    op.add_column(
        'attendance_sessions',
        sa.Column('presence_checks_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
    )
    op.add_column(
        'attendance_sessions',
        sa.Column('presence_demo_mode', sa.Boolean(), nullable=False, server_default=sa.text('false')),
    )
    op.add_column(
        'attendance_sessions',
        sa.Column('presence_interval_min_seconds', sa.Integer(), nullable=False, server_default=sa.text('300')),
    )
    op.add_column(
        'attendance_sessions',
        sa.Column('presence_interval_max_seconds', sa.Integer(), nullable=False, server_default=sa.text('900')),
    )


def downgrade() -> None:
    op.drop_column('attendance_sessions', 'presence_interval_max_seconds')
    op.drop_column('attendance_sessions', 'presence_interval_min_seconds')
    op.drop_column('attendance_sessions', 'presence_demo_mode')
    op.drop_column('attendance_sessions', 'presence_checks_enabled')
    op.drop_column('attendance_rounds', 'gps_failure_notified')
