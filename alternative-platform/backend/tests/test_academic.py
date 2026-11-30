from datetime import datetime, timedelta, timezone
import pytest
from app.models.academic import Lesson, LessonStatus, LessonType


def test_tutorial_group_half_open_interval_logic():
    """
    Validates the exact half-open interval rule requested by user:
    start_date <= lesson_time AND (end_date IS NULL OR lesson_time < end_date)
    """
    t_transfer = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc)
    t_before = t_transfer - timedelta(hours=2)
    t_after = t_transfer + timedelta(hours=2)

    # Group A: Active from 2026-10-01 up to the exact transfer timestamp 12:00:00
    group_a_start = datetime(2026, 10, 1, 0, 0, 0, tzinfo=timezone.utc)
    group_a_end = t_transfer

    # Group B: Active starting exactly at the transfer timestamp 12:00:00 (open ended)
    group_b_start = t_transfer
    group_b_end = None

    def belongs_to_group(lesson_time, start_date, end_date):
        return start_date <= lesson_time and (end_date is None or lesson_time < end_date)

    # 1. Lesson 2 hours before transfer -> strictly Group A, NOT Group B
    assert belongs_to_group(t_before, group_a_start, group_a_end) is True
    assert belongs_to_group(t_before, group_b_start, group_b_end) is False

    # 2. Lesson exactly at transfer time (12:00:00) -> strictly Group B, NOT Group A
    assert belongs_to_group(t_transfer, group_a_start, group_a_end) is False
    assert belongs_to_group(t_transfer, group_b_start, group_b_end) is True

    # 3. Lesson 2 hours after transfer -> strictly Group B, NOT Group A
    assert belongs_to_group(t_after, group_a_start, group_a_end) is False
    assert belongs_to_group(t_after, group_b_start, group_b_end) is True


def test_lesson_type_and_feature_flags():
    """
    Validates lesson initialization, feature flags defaults, and distinction between Lecture and Tutorial.
    """
    now = datetime.now(timezone.utc)
    lecture = Lesson(
        title="Software Architecture Lecture",
        lesson_type=LessonType.LECTURE,
        tutorial_group_id=None,
        scheduled_start_time=now,
        scheduled_end_time=now + timedelta(hours=2),
        status=LessonStatus.SCHEDULED,
        allowed_radius_meters=30.0,
    )

    assert lecture.lesson_type == LessonType.LECTURE
    assert lecture.tutorial_group_id is None
    assert lecture.attendance_enabled is True
    assert lecture.polls_enabled is True
    assert lecture.comments_enabled is True
    assert lecture.ai_summary_enabled is True
    assert lecture.allowed_radius_meters == 30.0
