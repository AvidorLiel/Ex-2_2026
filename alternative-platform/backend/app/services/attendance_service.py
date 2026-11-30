from datetime import datetime, timedelta, timezone
import math
import random
import secrets
from typing import Optional, Tuple
import uuid
from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import (
    CourseEnrollment,
    CourseStaff,
    Lesson,
    LessonType,
    StudentTutorialGroupHistory,
    TutorialGroupStaff,
)
from app.models.attendance import (
    AttendanceRecord,
    AttendanceRound,
    AttendanceRoundResult,
    AttendanceSession,
    AttendanceStatus,
    LocationCheckStatus,
    PresenceCheckStatus,
)
from app.models.auth import User


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    r = 6371000.0  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c


def evaluate_location(
    *,
    session_lat: Optional[float],
    session_lon: Optional[float],
    allowed_radius_meters: float,
    accuracy_auto_approve_meters: float,
    accuracy_retry_max_meters: float,
    student_lat: Optional[float],
    student_lon: Optional[float],
    accuracy_meters: Optional[float],
    unavailable_reason: Optional[str] = None,
) -> Tuple[LocationCheckStatus, Optional[float], str, str]:
    """
    Evaluate student location against Master Prompt Section 9 rules:
    - Accuracy <= 20m: eligible for automatic approval if distance <= radius (30m default).
    - Accuracy 20m < acc <= 50m: request another measurement (RETRY_NEEDED).
    - Accuracy > 50m or unavailable: fallback to shared QR (FALLBACK_SHARED_QR).
    - Distance > radius (when accuracy <= 20m): REJECTED_DISTANCE, does NOT block fallback to shared QR.
    Returns: (LocationCheckStatus, distance_meters, message_he, next_step)
    """
    if unavailable_reason or student_lat is None or student_lon is None or accuracy_meters is None:
        return (
            LocationCheckStatus.UNAVAILABLE,
            None,
            "שירותי המיקום אינם זמינים בדפדפן. ניתן לעבור לאימות באמצעות QR משותף.",
            "SHARED_QR",
        )

    if accuracy_meters > accuracy_retry_max_meters:
        return (
            LocationCheckStatus.FALLBACK_SHARED_QR,
            None,
            f"דיוק המיקום נמוך מדי ({accuracy_meters:.0f} מ'). יש להשתמש ב-QR משותף המוצג על המסך.",
            "SHARED_QR",
        )

    if accuracy_meters > accuracy_auto_approve_meters:
        return (
            LocationCheckStatus.RETRY_NEEDED,
            None,
            f"דיוק המיקום בינוני ({accuracy_meters:.0f} מ', נדרש עד {accuracy_auto_approve_meters:.0f} מ'). אנא נסה למדוד מיקום שוב.",
            "RETRY_LOCATION",
        )

    # Accuracy <= 20m: check distance if session has coordinates configured
    if session_lat is None or session_lon is None:
        # Classroom coordinates not configured: accuracy passed, allow personal QR
        return (
            LocationCheckStatus.APPROVED,
            0.0,
            "דיוק המיקום אומת. ניתן להמשיך לאימות QR אישי.",
            "PERSONAL_QR",
        )

    distance = haversine_meters(session_lat, session_lon, student_lat, student_lon)
    if distance <= allowed_radius_meters:
        return (
            LocationCheckStatus.APPROVED,
            round(distance, 2),
            f"המיקום אומת בהצלחה (מרחק {distance:.1f} מ' מהכיתה). המשך ל-QR אישי.",
            "PERSONAL_QR",
        )

    return (
        LocationCheckStatus.REJECTED_DISTANCE,
        round(distance, 2),
        f"המיקום שנמדד רחוק מהכיתה ({distance:.1f} מ' מתוך {allowed_radius_meters:.0f} מ'). באפשרותך לסרוק QR משותף או להגיש בקשה ידנית.",
        "SHARED_QR",
    )


async def get_lesson_or_404(db: AsyncSession, lesson_id: uuid.UUID) -> Lesson:
    res = await db.execute(select(Lesson).where(Lesson.id == lesson_id))
    lesson = res.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    return lesson


async def verify_staff_lesson_access(db: AsyncSession, user: User, lesson: Lesson) -> str:
    """
    Enforce server-side authorization for Lecturers, TAs, Admins, and Project Owners.
    TAs are strictly scoped to their assigned tutorial groups and cannot manage lectures.
    """
    active_role = getattr(user, "_active_role", "student")

    if active_role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students are not authorized to manage attendance sessions",
        )

    if active_role in ["project_owner", "administrator"]:
        return active_role

    if active_role == "teaching_assistant":
        if lesson.lesson_type != LessonType.TUTORIAL or lesson.tutorial_group_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teaching Assistants can only manage attendance for tutorial lessons",
            )
        ta_check = await db.execute(
            select(TutorialGroupStaff).where(
                TutorialGroupStaff.tutorial_group_id == lesson.tutorial_group_id,
                TutorialGroupStaff.user_id == user.id,
            )
        )
        if not ta_check.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teaching Assistant is not assigned to this tutorial group",
            )
        return active_role

    if active_role == "lecturer":
        staff_check = await db.execute(
            select(CourseStaff).where(
                CourseStaff.course_id == lesson.course_id,
                CourseStaff.user_id == user.id,
            )
        )
        if not staff_check.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Lecturer is not assigned to this course",
            )
        return active_role

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")


async def get_effective_tutorial_group_id(
    db: AsyncSession,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    lesson_time: datetime,
    fallback_group_id: Optional[uuid.UUID],
) -> Optional[uuid.UUID]:
    """Resolve student's tutorial group at lesson_time using half-open interval history."""
    hist_res = await db.execute(
        select(StudentTutorialGroupHistory).where(
            StudentTutorialGroupHistory.student_id == student_id,
            StudentTutorialGroupHistory.course_id == course_id,
            StudentTutorialGroupHistory.start_date <= lesson_time,
            or_(
                StudentTutorialGroupHistory.end_date.is_(None),
                lesson_time < StudentTutorialGroupHistory.end_date,
            ),
        )
    )
    hist = hist_res.scalar_one_or_none()
    return hist.tutorial_group_id if hist else fallback_group_id


async def verify_student_lesson_access(db: AsyncSession, user: User, lesson: Lesson) -> None:
    """
    Ensure student is enrolled in the course and, for tutorials, belongs to the tutorial group.
    """
    active_role = getattr(user, "_active_role", "student")
    if active_role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can submit student attendance verifications",
        )

    enr_res = await db.execute(
        select(CourseEnrollment).where(
            CourseEnrollment.course_id == lesson.course_id,
            CourseEnrollment.user_id == user.id,
            CourseEnrollment.is_active == True,
        )
    )
    enrollment = enr_res.scalar_one_or_none()
    if not enrollment:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student is not actively enrolled in this course",
        )

    if lesson.lesson_type == LessonType.TUTORIAL and lesson.tutorial_group_id is not None:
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
                detail="Student is not assigned to this tutorial group",
            )


async def get_or_create_attendance_record(
    db: AsyncSession,
    session_id: uuid.UUID,
    student_id: uuid.UUID,
) -> AttendanceRecord:
    """Concurrency-safe get-or-create using PostgreSQL ON CONFLICT DO NOTHING."""
    now = datetime.now(timezone.utc)
    stmt = (
        pg_insert(AttendanceRecord)
        .values(
            id=uuid.uuid4(),
            session_id=session_id,
            student_id=student_id,
            status=AttendanceStatus.ABSENT,
            is_provisional_duration=False,
            audit_history=[],
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["session_id", "student_id"])
    )
    await db.execute(stmt)
    res = await db.execute(
        select(AttendanceRecord).where(
            AttendanceRecord.session_id == session_id,
            AttendanceRecord.student_id == student_id,
        )
    )
    return res.scalar_one()


def generate_secure_token(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(24)}"


def next_presence_check_delay_seconds(
    min_seconds: int = 300,
    max_seconds: int = 900,
    demo_mode: bool = False,
) -> int:
    """
    Randomized presence check interval between 5 and 15 minutes (300–900 seconds),
    or 60 seconds in server-enforced Demo testing mode.
    """
    if demo_mode:
        return 60
    lo = max(300, min(900, int(min_seconds)))
    hi = max(lo, min(900, int(max_seconds)))
    return random.randint(lo, hi)


async def get_authorized_lesson_staff_user_ids(
    db: AsyncSession,
    lesson: Lesson,
) -> list[uuid.UUID]:
    """
    Return deduplicated user IDs of lecturers/TAs authorized for this lesson:
    - CourseStaff for the lesson's course.
    - For TUTORIAL lessons, also TutorialGroupStaff assigned to that tutorial group.
    """
    staff_ids: set[uuid.UUID] = set()
    cs_res = await db.execute(
        select(CourseStaff.user_id).where(CourseStaff.course_id == lesson.course_id)
    )
    for row in cs_res.fetchall():
        staff_ids.add(row[0])

    if lesson.lesson_type == LessonType.TUTORIAL and lesson.tutorial_group_id is not None:
        tg_res = await db.execute(
            select(TutorialGroupStaff.user_id).where(
                TutorialGroupStaff.tutorial_group_id == lesson.tutorial_group_id
            )
        )
        for row in tg_res.fetchall():
            staff_ids.add(row[0])

    return list(staff_ids)
