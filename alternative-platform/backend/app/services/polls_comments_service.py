"""
Service layer for Stage 3: Polls, Comments, Notifications.
Reuses authorization helpers from attendance_service where possible.
"""
from datetime import datetime, timezone
from typing import List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.academic import (
    CourseEnrollment,
    CourseStaff,
    Lesson,
    LessonType,
    StudentTutorialGroupHistory,
    TutorialGroupStaff,
)
from app.models.attendance import AttendanceRecord, AttendanceSession, AttendanceStatus
from app.models.auth import User
from app.models.polls_comments import (
    Comment,
    CommentReply,
    Notification,
    Poll,
    PollAnswer,
    PollOption,
    PollParticipant,
    PollResponse,
    PollStatus,
)
from app.services.attendance_service import (
    get_effective_tutorial_group_id,
    get_lesson_or_404,
    verify_staff_lesson_access,
)


# ---------------------------------------------------------------------------
# Re-export helpers that callers may import from here
# ---------------------------------------------------------------------------
get_lesson_or_404 = get_lesson_or_404
verify_staff_lesson_access = verify_staff_lesson_access


# ---------------------------------------------------------------------------
# Student lesson access check
# ---------------------------------------------------------------------------

async def verify_student_lesson_access(
    db: AsyncSession,
    user: User,
    lesson: Lesson,
) -> None:
    """
    Ensure the student is enrolled in the course for this lesson.
    For TUTORIAL lessons, also verify they belong (or belonged) to the tutorial group.
    Staff roles are always permitted.
    """
    active_role = getattr(user, "_active_role", "student")
    if active_role in ["project_owner", "administrator", "lecturer", "teaching_assistant"]:
        return

    # Student must be actively enrolled in the course
    enroll_res = await db.execute(
        select(CourseEnrollment).where(
            CourseEnrollment.course_id == lesson.course_id,
            CourseEnrollment.user_id == user.id,
            CourseEnrollment.is_active == True,
        )
    )
    enrollment = enroll_res.scalar_one_or_none()
    if not enrollment:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="לא רשום לקורס זה",
        )

    if lesson.lesson_type == LessonType.TUTORIAL and lesson.tutorial_group_id:
        # Check student's tutorial group at lesson time using half-open interval history
        effective_group_id = await get_effective_tutorial_group_id(
            db,
            student_id=user.id,
            course_id=lesson.course_id,
            lesson_time=lesson.scheduled_start_time,
            fallback_group_id=enrollment.current_tutorial_group_id,
        )
        if effective_group_id != lesson.tutorial_group_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="אין לך גישה לשיעור תרגול זה",
            )


# ---------------------------------------------------------------------------
# Comment authorization helper
# ---------------------------------------------------------------------------

async def verify_comment_access(
    db: AsyncSession,
    user: User,
    lesson: Lesson,
) -> None:
    """
    For reading and creating comments:
    - Staff with lesson access: always allowed.
    - Students: must be enrolled; tutorial lessons scoped to their tutorial group.
    """
    active_role = getattr(user, "_active_role", "student")
    if active_role in ["project_owner", "administrator"]:
        return
    if active_role in ["lecturer", "teaching_assistant"]:
        await verify_staff_lesson_access(db, user, lesson)
        return
    # student
    await verify_student_lesson_access(db, user, lesson)


# ---------------------------------------------------------------------------
# Poll participant snapshot
# ---------------------------------------------------------------------------

async def get_present_students_snapshot(
    db: AsyncSession,
    lesson_id: uuid.UUID,
) -> List[uuid.UUID]:
    """
    Returns UUIDs of students with status=PRESENT in attendance_records for
    any attendance session for this lesson at this moment.
    Returns [] if no attendance data exists.
    """
    # Find attendance sessions for this lesson
    session_res = await db.execute(
        select(AttendanceSession).where(AttendanceSession.lesson_id == lesson_id)
    )
    sessions = session_res.scalars().all()
    if not sessions:
        return []

    session_ids = [s.id for s in sessions]
    record_res = await db.execute(
        select(AttendanceRecord.student_id).where(
            and_(
                AttendanceRecord.session_id.in_(session_ids),
                AttendanceRecord.status == AttendanceStatus.PRESENT,
            )
        )
    )
    student_ids = list({row[0] for row in record_res.fetchall()})
    return student_ids


# ---------------------------------------------------------------------------
# Poll auto-close check
# ---------------------------------------------------------------------------

async def check_auto_close(db: AsyncSession, poll: Poll) -> bool:
    """
    If all participant snapshot members have responded, auto-close the poll.
    Uses row-level locking on the poll to prevent concurrent auto-close races.
    Returns True if auto-closed in this call.
    If participant_count == 0 (no snapshot), do NOT auto-close.
    """
    locked_res = await db.execute(
        select(Poll).where(Poll.id == poll.id).with_for_update()
    )
    locked_poll = locked_res.scalar_one()

    if locked_poll.status == PollStatus.CLOSED:
        return False

    # Reload participants
    part_res = await db.execute(
        select(PollParticipant).where(PollParticipant.poll_id == locked_poll.id)
    )
    participants = part_res.scalars().all()

    if not participants:
        # No snapshot: manual close only
        return False

    all_responded = all(p.has_responded for p in participants)
    if all_responded:
        locked_poll.status = PollStatus.CLOSED
        locked_poll.auto_closed = True
        locked_poll.closed_at = datetime.now(timezone.utc)
        db.add(locked_poll)
        await db.flush()
        return True
    return False


# ---------------------------------------------------------------------------
# Poll visibility helpers
# ---------------------------------------------------------------------------

def can_student_view_poll(user: User, poll: Poll) -> bool:
    from app.models.polls_comments import PollVisibility
    active_role = getattr(user, "_active_role", "student")
    if active_role != "student":
        return True
    return poll.visibility == PollVisibility.EVERYONE


def can_view_results(user: User, poll: Poll) -> bool:
    from app.models.polls_comments import PollVisibility
    active_role = getattr(user, "_active_role", "student")
    if active_role != "student":
        return True
    # Students: only if EVERYONE and CLOSED
    return poll.visibility == PollVisibility.EVERYONE and poll.status == PollStatus.CLOSED


# ---------------------------------------------------------------------------
# Poll result computation
# ---------------------------------------------------------------------------

async def compute_poll_results(db: AsyncSession, poll: Poll):
    """
    Compute results dict for a poll:
    - MULTIPLE_CHOICE / CHECKBOXES / TRUE_FALSE: option counts + percentages
    - SHORT_ANSWER: list of text responses
    - RATING_SCALE: average rating value
    Returns (results_list_or_None, text_responses_or_None, rating_average_or_None)
    """
    from app.models.polls_comments import PollType, PollAnswer, PollOption
    from app.schemas.polls_comments import PollResultItem

    poll_type = poll.poll_type

    # Count total responses
    resp_res = await db.execute(
        select(PollResponse).where(PollResponse.poll_id == poll.id)
    )
    total_responses = len(resp_res.scalars().all())

    if poll_type == PollType.SHORT_ANSWER:
        ans_res = await db.execute(
            select(PollAnswer.text_answer).where(
                PollAnswer.poll_id == poll.id,
                PollAnswer.text_answer.isnot(None),
            )
        )
        texts = [r[0] for r in ans_res.fetchall() if r[0]]
        return None, texts, None

    if poll_type == PollType.RATING_SCALE:
        ans_res = await db.execute(
            select(PollAnswer.rating_value).where(
                PollAnswer.poll_id == poll.id,
                PollAnswer.rating_value.isnot(None),
            )
        )
        values = [r[0] for r in ans_res.fetchall() if r[0] is not None]
        avg = round(sum(values) / len(values), 2) if values else None
        return None, None, avg

    # Choice-based: MULTIPLE_CHOICE, CHECKBOXES, TRUE_FALSE
    opt_res = await db.execute(
        select(PollOption).where(PollOption.poll_id == poll.id).order_by(PollOption.display_order)
    )
    options = opt_res.scalars().all()

    results = []
    for opt in options:
        count_res = await db.execute(
            select(PollAnswer).where(
                PollAnswer.poll_id == poll.id,
                PollAnswer.option_id == opt.id,
            )
        )
        count = len(count_res.scalars().all())
        pct = round(count / total_responses * 100, 1) if total_responses > 0 else 0.0
        results.append(
            PollResultItem(
                option_id=opt.id,
                option_text=opt.option_text,
                count=count,
                percentage=pct,
            )
        )
    return results, None, None


# ---------------------------------------------------------------------------
# Notification creation helper
# ---------------------------------------------------------------------------

async def create_notification(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    title: str,
    message: str,
    notification_type: str,
    reference_id: Optional[uuid.UUID] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        reference_id=reference_id,
    )
    db.add(notif)
    await db.flush()
    return notif
