"""002_attendance_schema

Revision ID: 002_attendance_schema
Revises: 001_initial_core
Create Date: 2026-11-24 20:50:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '002_attendance_schema'
down_revision: Union[str, None] = '001_initial_core'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. attendance_sessions
    op.create_table(
        'attendance_sessions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('lesson_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('opened_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('closed_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('status', sa.Enum('OPEN', 'CLOSED', name='attendancesessionstatus'), nullable=False),
        sa.Column('verification_mode', sa.Enum('DEFAULT', 'SHARED_QR_FIRST', name='verificationmode'), nullable=False),
        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('allowed_radius_meters', sa.Float(), nullable=False),
        sa.Column('accuracy_auto_approve_meters', sa.Float(), nullable=False),
        sa.Column('accuracy_retry_max_meters', sa.Float(), nullable=False),
        sa.Column('shared_qr_interval_ms', sa.Integer(), nullable=False),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['closed_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['opened_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('lesson_id', name='uq_attendance_session_lesson'),
    )
    op.create_index(op.f('ix_attendance_sessions_id'), 'attendance_sessions', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_sessions_lesson_id'), 'attendance_sessions', ['lesson_id'], unique=True)
    op.create_index(op.f('ix_attendance_sessions_status'), 'attendance_sessions', ['status'], unique=False)

    # 2. attendance_rounds
    op.create_table(
        'attendance_rounds',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('round_number', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column(
            'verification_mode',
            postgresql.ENUM('DEFAULT', 'SHARED_QR_FIRST', name='verificationmode', create_type=False),
            nullable=False,
        ),
        sa.Column('opened_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('closed_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['closed_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['opened_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['session_id'], ['attendance_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id', 'round_number', name='uq_attendance_round_number'),
    )
    op.create_index(op.f('ix_attendance_rounds_id'), 'attendance_rounds', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_rounds_session_id'), 'attendance_rounds', ['session_id'], unique=False)
    op.create_index(op.f('ix_attendance_rounds_is_active'), 'attendance_rounds', ['is_active'], unique=False)
    op.create_index(
        'ix_one_active_round_per_session',
        'attendance_rounds',
        ['session_id'],
        unique=True,
        postgresql_where=sa.text('is_active = true'),
    )

    # 3. attendance_records
    op.create_table(
        'attendance_records',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            'status',
            sa.Enum('PRESENT', 'ABSENT', 'LATE', 'INCONCLUSIVE', 'EXCUSED', name='attendancestatus'),
            nullable=False,
        ),
        sa.Column('entry_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('exit_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_provisional_duration', sa.Boolean(), nullable=False),
        sa.Column('manual_override_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('manual_override_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('manual_override_reason', sa.Text(), nullable=True),
        sa.Column('audit_history', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['manual_override_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['session_id'], ['attendance_sessions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id', 'student_id', name='uq_attendance_record_session_student'),
    )
    op.create_index(op.f('ix_attendance_records_id'), 'attendance_records', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_records_session_id'), 'attendance_records', ['session_id'], unique=False)
    op.create_index(op.f('ix_attendance_records_student_id'), 'attendance_records', ['student_id'], unique=False)
    op.create_index(op.f('ix_attendance_records_status'), 'attendance_records', ['status'], unique=False)

    # 4. attendance_round_results
    op.create_table(
        'attendance_round_results',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('round_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('record_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            'status',
            sa.Enum('PENDING', 'PRESENT', 'INCONCLUSIVE', 'FAILED', name='roundresultstatus'),
            nullable=False,
        ),
        sa.Column(
            'method_used',
            sa.Enum('LOCATION_AND_PERSONAL_QR', 'SHARED_QR', 'MANUAL', name='verificationmethod'),
            nullable=True,
        ),
        sa.Column(
            'location_status',
            sa.Enum(
                'APPROVED',
                'RETRY_NEEDED',
                'FALLBACK_SHARED_QR',
                'REJECTED_DISTANCE',
                'UNAVAILABLE',
                name='locationcheckstatus',
            ),
            nullable=True,
        ),
        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('accuracy_meters', sa.Float(), nullable=True),
        sa.Column('distance_meters', sa.Float(), nullable=True),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['record_id'], ['attendance_records.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['round_id'], ['attendance_rounds.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('round_id', 'student_id', name='uq_attendance_round_result_student'),
    )
    op.create_index(op.f('ix_attendance_round_results_id'), 'attendance_round_results', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_round_results_round_id'), 'attendance_round_results', ['round_id'], unique=False)
    op.create_index(op.f('ix_attendance_round_results_record_id'), 'attendance_round_results', ['record_id'], unique=False)
    op.create_index(op.f('ix_attendance_round_results_student_id'), 'attendance_round_results', ['student_id'], unique=False)

    # 5. attendance_qr_tokens
    op.create_table(
        'attendance_qr_tokens',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('round_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('token_type', sa.Enum('PERSONAL', 'SHARED_CHALLENGE', name='qrtokentype'), nullable=False),
        sa.Column('token_value', sa.String(length=255), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('is_used', sa.Boolean(), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['round_id'], ['attendance_rounds.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_attendance_qr_tokens_id'), 'attendance_qr_tokens', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_qr_tokens_round_id'), 'attendance_qr_tokens', ['round_id'], unique=False)
    op.create_index(op.f('ix_attendance_qr_tokens_student_id'), 'attendance_qr_tokens', ['student_id'], unique=False)
    op.create_index(op.f('ix_attendance_qr_tokens_token_type'), 'attendance_qr_tokens', ['token_type'], unique=False)
    op.create_index(op.f('ix_attendance_qr_tokens_token_value'), 'attendance_qr_tokens', ['token_value'], unique=True)
    op.create_index(op.f('ix_attendance_qr_tokens_expires_at'), 'attendance_qr_tokens', ['expires_at'], unique=False)

    # 6. attendance_presence_checks
    op.create_table(
        'attendance_presence_checks',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('record_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=False),
        sa.Column('checked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            'status',
            sa.Enum('PENDING', 'SUCCESS', 'INCONCLUSIVE', name='presencecheckstatus'),
            nullable=False,
        ),
        sa.Column('check_method', sa.String(length=50), nullable=False),
        sa.Column('failure_reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['record_id'], ['attendance_records.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['session_id'], ['attendance_sessions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_attendance_presence_checks_id'), 'attendance_presence_checks', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_presence_checks_record_id'), 'attendance_presence_checks', ['record_id'], unique=False)
    op.create_index(op.f('ix_attendance_presence_checks_session_id'), 'attendance_presence_checks', ['session_id'], unique=False)
    op.create_index(op.f('ix_attendance_presence_checks_student_id'), 'attendance_presence_checks', ['student_id'], unique=False)
    op.create_index(op.f('ix_attendance_presence_checks_status'), 'attendance_presence_checks', ['status'], unique=False)

    # 7. attendance_manual_requests
    op.create_table(
        'attendance_manual_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('record_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('round_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column(
            'status',
            sa.Enum('PENDING', 'APPROVED', 'REJECTED', name='manualrequeststatus'),
            nullable=False,
        ),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reviewed_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('review_note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['record_id'], ['attendance_records.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['round_id'], ['attendance_rounds.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['session_id'], ['attendance_sessions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_attendance_manual_requests_id'), 'attendance_manual_requests', ['id'], unique=False)
    op.create_index(op.f('ix_attendance_manual_requests_record_id'), 'attendance_manual_requests', ['record_id'], unique=False)
    op.create_index(op.f('ix_attendance_manual_requests_session_id'), 'attendance_manual_requests', ['session_id'], unique=False)
    op.create_index(op.f('ix_attendance_manual_requests_student_id'), 'attendance_manual_requests', ['student_id'], unique=False)
    op.create_index(op.f('ix_attendance_manual_requests_status'), 'attendance_manual_requests', ['status'], unique=False)


def downgrade() -> None:
    op.drop_table('attendance_manual_requests')
    op.drop_table('attendance_presence_checks')
    op.drop_table('attendance_qr_tokens')
    op.drop_table('attendance_round_results')
    op.drop_table('attendance_records')
    op.drop_index('ix_one_active_round_per_session', table_name='attendance_rounds')
    op.drop_table('attendance_rounds')
    op.drop_table('attendance_sessions')

    for enum_name in [
        'manualrequeststatus',
        'presencecheckstatus',
        'qrtokentype',
        'locationcheckstatus',
        'verificationmethod',
        'roundresultstatus',
        'attendancestatus',
        'verificationmode',
        'attendancesessionstatus',
    ]:
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)
