"""003_polls_comments_notifications

Revision ID: 003_polls_comments_notifications
Revises: 002_attendance_schema
Create Date: 2026-11-25 09:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '003_polls_comments_notifications'
down_revision: Union[str, None] = '002_attendance_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. comments
    op.create_table(
        'comments',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('lesson_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('course_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tutorial_group_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('author_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            'category',
            sa.Enum('QUESTION', 'THOUGHT', 'REFLECTION', 'SUGGESTION', name='commentcategory'),
            nullable=False,
        ),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tutorial_group_id'], ['tutorial_groups.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_comments_id'), 'comments', ['id'], unique=False)
    op.create_index(op.f('ix_comments_lesson_id'), 'comments', ['lesson_id'], unique=False)
    op.create_index(op.f('ix_comments_course_id'), 'comments', ['course_id'], unique=False)
    op.create_index(op.f('ix_comments_tutorial_group_id'), 'comments', ['tutorial_group_id'], unique=False)
    op.create_index(op.f('ix_comments_author_id'), 'comments', ['author_id'], unique=False)

    # 2. comment_replies
    op.create_table(
        'comment_replies',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('comment_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('author_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            'visibility',
            sa.Enum('PUBLIC', 'PRIVATE', name='replyvisibility'),
            nullable=False,
        ),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['comment_id'], ['comments.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_comment_replies_id'), 'comment_replies', ['id'], unique=False)
    op.create_index(op.f('ix_comment_replies_comment_id'), 'comment_replies', ['comment_id'], unique=False)
    op.create_index(op.f('ix_comment_replies_author_id'), 'comment_replies', ['author_id'], unique=False)

    # 3. polls
    op.create_table(
        'polls',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('lesson_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('course_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tutorial_group_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('closed_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column(
            'poll_type',
            sa.Enum('MULTIPLE_CHOICE', 'CHECKBOXES', 'TRUE_FALSE', 'SHORT_ANSWER', 'RATING_SCALE', name='polltype'),
            nullable=False,
        ),
        sa.Column(
            'visibility',
            sa.Enum('LECTURER_ONLY', 'EVERYONE', name='pollvisibility'),
            nullable=False,
        ),
        sa.Column(
            'status',
            sa.Enum('OPEN', 'CLOSED', name='pollstatus'),
            nullable=False,
        ),
        sa.Column('rating_min', sa.Integer(), nullable=False),
        sa.Column('rating_max', sa.Integer(), nullable=False),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('auto_closed', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['closed_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tutorial_group_id'], ['tutorial_groups.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_polls_id'), 'polls', ['id'], unique=False)
    op.create_index(op.f('ix_polls_lesson_id'), 'polls', ['lesson_id'], unique=False)
    op.create_index(op.f('ix_polls_course_id'), 'polls', ['course_id'], unique=False)
    op.create_index(op.f('ix_polls_tutorial_group_id'), 'polls', ['tutorial_group_id'], unique=False)
    op.create_index(op.f('ix_polls_status'), 'polls', ['status'], unique=False)

    # 4. poll_options
    op.create_table(
        'poll_options',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('poll_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('option_text', sa.String(length=500), nullable=False),
        sa.Column('display_order', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['poll_id'], ['polls.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_poll_options_id'), 'poll_options', ['id'], unique=False)
    op.create_index(op.f('ix_poll_options_poll_id'), 'poll_options', ['poll_id'], unique=False)

    # 5. poll_participants
    op.create_table(
        'poll_participants',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('poll_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('has_responded', sa.Boolean(), nullable=False),
        sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['poll_id'], ['polls.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('poll_id', 'student_id', name='uq_poll_participant_student'),
    )
    op.create_index(op.f('ix_poll_participants_id'), 'poll_participants', ['id'], unique=False)
    op.create_index(op.f('ix_poll_participants_poll_id'), 'poll_participants', ['poll_id'], unique=False)
    op.create_index(op.f('ix_poll_participants_student_id'), 'poll_participants', ['student_id'], unique=False)

    # 6. poll_responses
    op.create_table(
        'poll_responses',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('poll_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['poll_id'], ['polls.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('poll_id', 'student_id', name='uq_poll_response_student'),
    )
    op.create_index(op.f('ix_poll_responses_id'), 'poll_responses', ['id'], unique=False)
    op.create_index(op.f('ix_poll_responses_poll_id'), 'poll_responses', ['poll_id'], unique=False)
    op.create_index(op.f('ix_poll_responses_student_id'), 'poll_responses', ['student_id'], unique=False)

    # 7. poll_answers
    op.create_table(
        'poll_answers',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('response_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('poll_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('option_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('text_answer', sa.Text(), nullable=True),
        sa.Column('rating_value', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['option_id'], ['poll_options.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['poll_id'], ['polls.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['response_id'], ['poll_responses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_poll_answers_id'), 'poll_answers', ['id'], unique=False)
    op.create_index(op.f('ix_poll_answers_response_id'), 'poll_answers', ['response_id'], unique=False)
    op.create_index(op.f('ix_poll_answers_poll_id'), 'poll_answers', ['poll_id'], unique=False)
    op.create_index(op.f('ix_poll_answers_option_id'), 'poll_answers', ['option_id'], unique=False)

    # 8. notifications
    op.create_table(
        'notifications',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('notification_type', sa.String(length=50), nullable=False),
        sa.Column('reference_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('is_read', sa.Boolean(), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_notifications_id'), 'notifications', ['id'], unique=False)
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)
    op.create_index(op.f('ix_notifications_notification_type'), 'notifications', ['notification_type'], unique=False)
    op.create_index(op.f('ix_notifications_is_read'), 'notifications', ['is_read'], unique=False)


def downgrade() -> None:
    op.drop_table('notifications')
    op.drop_table('poll_answers')
    op.drop_table('poll_responses')
    op.drop_table('poll_participants')
    op.drop_table('poll_options')
    op.drop_table('polls')
    op.drop_table('comment_replies')
    op.drop_table('comments')

    for enum_name in [
        'pollstatus',
        'pollvisibility',
        'polltype',
        'replyvisibility',
        'commentcategory',
    ]:
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)
