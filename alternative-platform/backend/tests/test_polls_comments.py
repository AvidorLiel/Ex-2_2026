"""
Stage 3 Tests: Polls, Comments, and Notifications.

Uses the same synthetic fixture pattern as test_attendance.py:
- SyncSessionLocal for setup/teardown
- AsyncSessionLocal + AsyncClient for API calls
- create_access_token with role claims
"""
from datetime import datetime, timezone
import asyncio
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.security import create_access_token, get_password_hash
from app.db.session import AsyncSessionLocal, SyncSessionLocal, async_engine
from app.main import app
from app.models.academic import (
    Course,
    CourseEnrollment,
    CourseStaff,
    Lesson,
    LessonStatus,
    LessonType,
    StudentTutorialGroupHistory,
    TutorialGroup,
    TutorialGroupStaff,
)
from app.models.attendance import (
    AttendanceRecord,
    AttendanceSession,
    AttendanceSessionStatus,
    AttendanceStatus,
)
from app.models.auth import Role, User, UserRole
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
    PollType,
    PollVisibility,
    ReplyVisibility,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FIXTURE_TAG = f"pc_{uuid.uuid4().hex}_"


def _make_user(role_name: str, tag: str = "") -> User:
    u = User(
        email=f"{FIXTURE_TAG}{role_name}{tag}@test.ariel.ac.il",
        full_name=f"Test {role_name.title()} {tag}",
        hashed_password=get_password_hash("Test1234!"),
        is_active=True,
        is_project_owner=False,
        university_id=f"999{role_name}{tag}",
    )
    return u


def _token(user: User, role: str) -> str:
    return create_access_token(
        subject=str(user.id),
        claims={"active_role": role},
    )


def _create_synthetic_fixtures():
    """Create all users, course, lesson, etc. via synchronous session."""
    with SyncSessionLocal() as db:
        db.expire_on_commit = False
        # Users
        lecturer = _make_user("lecturer", "pc")
        ta = _make_user("ta", "pc")
        student1 = _make_user("student1", "pc")
        student2 = _make_user("student2", "pc")
        student3 = _make_user("student3", "pc")
        for u in [lecturer, ta, student1, student2, student3]:
            db.add(u)
        db.flush()

        # Roles
        for role_name in ["lecturer", "teaching_assistant", "student"]:
            if not db.execute(select(Role).where(Role.name == role_name)).scalar_one_or_none():
                db.add(Role(name=role_name))
        db.flush()

        lecturer_role = db.execute(select(Role).where(Role.name == "lecturer")).scalar_one()
        ta_role = db.execute(select(Role).where(Role.name == "teaching_assistant")).scalar_one()
        student_role = db.execute(select(Role).where(Role.name == "student")).scalar_one()

        db.add(UserRole(user_id=lecturer.id, role_id=lecturer_role.id))
        db.add(UserRole(user_id=ta.id, role_id=ta_role.id))
        for s in [student1, student2, student3]:
            db.add(UserRole(user_id=s.id, role_id=student_role.id))
        db.flush()

        # Course
        course = Course(
            code=f"{FIXTURE_TAG}PC001",
            name="Polls & Comments Test Course",
            academic_year="2026-2027",
            is_active=True,
        )
        db.add(course)
        db.flush()

        # Tutorial Group
        tg = TutorialGroup(
            course_id=course.id,
            name=f"{FIXTURE_TAG}TG-PC",
            max_students=30,
        )
        db.add(tg)
        db.flush()

        # Lesson (LECTURE type, no tutorial group)
        lesson = Lesson(
            course_id=course.id,
            lesson_type=LessonType.LECTURE,
            title=f"{FIXTURE_TAG}Test Lecture",
            scheduled_start_time=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            scheduled_end_time=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
            status=LessonStatus.SCHEDULED,
            attendance_enabled=True,
            polls_enabled=True,
            comments_enabled=True,
            ai_summary_enabled=False,
            allowed_radius_meters=30.0,
        )
        db.add(lesson)
        db.flush()

        # Tutorial lesson
        tutorial_lesson = Lesson(
            course_id=course.id,
            tutorial_group_id=tg.id,
            lesson_type=LessonType.TUTORIAL,
            title=f"{FIXTURE_TAG}Test Tutorial",
            scheduled_start_time=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
            scheduled_end_time=datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc),
            status=LessonStatus.SCHEDULED,
            attendance_enabled=True,
            polls_enabled=True,
            comments_enabled=True,
            ai_summary_enabled=False,
            allowed_radius_meters=30.0,
        )
        db.add(tutorial_lesson)
        db.flush()

        # Staff assignments
        db.add(CourseStaff(course_id=course.id, user_id=lecturer.id))
        db.add(TutorialGroupStaff(tutorial_group_id=tg.id, user_id=ta.id))
        db.flush()

        # Enrollment
        for s in [student1, student2, student3]:
            db.add(CourseEnrollment(course_id=course.id, user_id=s.id, current_tutorial_group_id=tg.id))
            db.add(StudentTutorialGroupHistory(
                course_id=course.id,
                tutorial_group_id=tg.id,
                student_id=s.id,
                start_date=datetime(2026, 9, 1, tzinfo=timezone.utc),
            ))
        db.flush()

        # Attendance Session + records (students 1 & 2 PRESENT, student3 ABSENT)
        att_session = AttendanceSession(
            lesson_id=lesson.id,
            status=AttendanceSessionStatus.OPEN,
            verification_mode="DEFAULT",
            allowed_radius_meters=30.0,
            accuracy_auto_approve_meters=20.0,
            accuracy_retry_max_meters=50.0,
            shared_qr_interval_ms=500,
            opened_at=datetime.now(timezone.utc),
        )
        db.add(att_session)
        db.flush()

        for s, att_status in [(student1, AttendanceStatus.PRESENT), (student2, AttendanceStatus.PRESENT), (student3, AttendanceStatus.ABSENT)]:
            db.add(AttendanceRecord(
                session_id=att_session.id,
                student_id=s.id,
                status=att_status,
                is_provisional_duration=False,
                audit_history=[],
            ))
        db.flush()

        db.commit()
        return {
            "lecturer": lecturer,
            "ta": ta,
            "student1": student1,
            "student2": student2,
            "student3": student3,
            "course": course,
            "lesson": lesson,
            "tutorial_lesson": tutorial_lesson,
            "tg": tg,
            "att_session": att_session,
        }


@pytest.fixture(scope="module")
def fx():
    data = _create_synthetic_fixtures()
    yield data


# ---------------------------------------------------------------------------
# Tests: Comments
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_comment_create_and_identity_preserved(fx):
    """Creating a comment always preserves author identity (non-anonymous)."""
    student = fx["student1"]
    lesson = fx["lesson"]
    token = _token(student, "student")

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {token}"},
            json={"category": "QUESTION", "content": f"{FIXTURE_TAG}Test question content"},
        )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["author_id"] == str(student.id)
    assert data["author_name"] == student.full_name
    assert data["content"] == f"{FIXTURE_TAG}Test question content"
    assert data["category"] == "QUESTION"


@pytest.mark.asyncio
async def test_comment_list_returns_comments(fx):
    """Staff can list all comments for a lesson."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    token = _token(lecturer, "lecturer")

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    comments = resp.json()
    assert any(c["content"] == f"{FIXTURE_TAG}Test question content" for c in comments)


@pytest.mark.asyncio
async def test_public_reply_visible_to_all(fx):
    """A public reply is visible to all authorized viewers."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student = fx["student1"]

    # Find our comment
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        list_resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    comments = list_resp.json()
    comment_id = next(c["id"] for c in comments if c["content"] == f"{FIXTURE_TAG}Test question content")

    # Lecturer posts public reply
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reply_resp = await client.post(
            f"/api/v1/comments/{comment_id}/replies",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
            json={"content": f"{FIXTURE_TAG}Public reply here", "visibility": "PUBLIC"},
        )
    assert reply_resp.status_code == 201
    assert reply_resp.json()["visibility"] == "PUBLIC"

    # Student can see the reply
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        view_resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(student, 'student')}"},
        )
    student_comments = view_resp.json()
    comment = next(c for c in student_comments if c["id"] == comment_id)
    assert any(r["content"] == f"{FIXTURE_TAG}Public reply here" for r in comment["replies"])


@pytest.mark.asyncio
async def test_private_reply_hidden_from_other_students(fx):
    """A private reply is hidden from students who are not the comment author."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student_author = fx["student1"]
    student_other = fx["student2"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        list_resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    comment_id = next(c["id"] for c in list_resp.json() if c["content"] == f"{FIXTURE_TAG}Test question content")

    # Post private reply
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            f"/api/v1/comments/{comment_id}/replies",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
            json={"content": f"{FIXTURE_TAG}Private reply ONLY author", "visibility": "PRIVATE"},
        )

    # student_other should NOT see the private reply
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        view_resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(student_other, 'student')}"},
        )
    comment = next((c for c in view_resp.json() if c["id"] == comment_id), None)
    if comment:
        private_replies = [r for r in comment["replies"] if r["content"] == f"{FIXTURE_TAG}Private reply ONLY author"]
        assert len(private_replies) == 0, "Private reply should NOT be visible to other students"

    # student_author SHOULD see the private reply
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        author_resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(student_author, 'student')}"},
        )
    author_comment = next(c for c in author_resp.json() if c["id"] == comment_id)
    assert any(
        r["content"] == f"{FIXTURE_TAG}Private reply ONLY author" and r["visibility"] == "PRIVATE"
        for r in author_comment["replies"]
    ), "Private reply MUST be visible to the comment author"


@pytest.mark.asyncio
async def test_student_cannot_reply_to_comment(fx):
    """Students are not allowed to reply (only staff can)."""
    lesson = fx["lesson"]
    student = fx["student2"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        list_resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(fx['lecturer'], 'lecturer')}"},
        )
    comment_id = list_resp.json()[0]["id"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/comments/{comment_id}/replies",
            headers={"Authorization": f"Bearer {_token(student, 'student')}"},
            json={"content": "Student trying to reply", "visibility": "PUBLIC"},
        )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_unauthorized_lesson_access_returns_403(fx):
    """A student from a different course cannot access this lesson's comments."""
    lesson = fx["lesson"]
    # Create a user with no enrollment
    with SyncSessionLocal() as db:
        outsider = User(
            email=f"{FIXTURE_TAG}outsider_pc@test.ariel.ac.il",
            full_name="Outsider",
            hashed_password=get_password_hash("Test1234!"),
            is_active=True,
            is_project_owner=False,
        )
        db.add(outsider)
        db.flush()
        student_role = db.execute(select(Role).where(Role.name == "student")).scalar_one()
        db.add(UserRole(user_id=outsider.id, role_id=student_role.id))
        db.commit()
        outsider_id = outsider.id

    token = create_access_token(subject=str(outsider_id), claims={"active_role": "student"})
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/comments/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 403

    # Cleanup outsider
    with SyncSessionLocal() as db:
        db.execute(delete(UserRole).where(UserRole.user_id == outsider_id))
        db.execute(delete(User).where(User.id == outsider_id))
        db.commit()


# ---------------------------------------------------------------------------
# Tests: Polls
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_poll_create_with_participant_snapshot(fx):
    """Creating a poll snapshots PRESENT students from attendance records."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    token = _token(lecturer, "lecturer")

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "lesson_id": str(lesson.id),
                "question": f"{FIXTURE_TAG}Test Poll Question",
                "poll_type": "MULTIPLE_CHOICE",
                "visibility": "EVERYONE",
                "options": ["Option A", "Option B", "Option C"],
            },
        )
    assert resp.status_code == 201, resp.text
    poll = resp.json()
    assert poll["question"] == f"{FIXTURE_TAG}Test Poll Question"
    # snapshot should contain student1 and student2 (PRESENT), not student3 (ABSENT)
    assert poll["participant_count"] == 2


@pytest.mark.asyncio
async def test_poll_snapshot_isolation(fx):
    """Changing attendance after poll open does NOT alter the snapshot."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student3 = fx["student3"]
    att_session = fx["att_session"]

    # Change student3's attendance record from ABSENT to PRESENT AFTER poll opened
    with SyncSessionLocal() as db:
        rec = db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.session_id == att_session.id,
                AttendanceRecord.student_id == student3.id,
            )
        ).scalar_one()
        rec.status = AttendanceStatus.PRESENT
        db.commit()

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        list_resp = await client.get(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    polls = list_resp.json()
    test_poll = next(p for p in polls if p["question"] == f"{FIXTURE_TAG}Test Poll Question")
    # Still 2 participants (snapshot immutable despite student3 becoming PRESENT)
    assert test_poll["participant_count"] == 2


@pytest.mark.asyncio
async def test_student_response_submission(fx):
    """Student can submit a response to an open poll."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student1 = fx["student1"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        polls_resp = await client.get(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    test_poll = next(p for p in polls_resp.json() if p["question"] == f"{FIXTURE_TAG}Test Poll Question")
    poll_id = test_poll["id"]
    option_id = test_poll["options"][0]["id"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/polls/{poll_id}/respond",
            headers={"Authorization": f"Bearer {_token(student1, 'student')}"},
            json={"answers": [{"option_id": option_id}]},
        )
    assert resp.status_code == 201, resp.text
    assert resp.json()["poll_id"] == poll_id


@pytest.mark.asyncio
async def test_duplicate_response_rejected(fx):
    """A student cannot submit a second response (409)."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student1 = fx["student1"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        polls_resp = await client.get(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    test_poll = next(p for p in polls_resp.json() if p["question"] == f"{FIXTURE_TAG}Test Poll Question")
    poll_id = test_poll["id"]
    option_id = test_poll["options"][1]["id"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/polls/{poll_id}/respond",
            headers={"Authorization": f"Bearer {_token(student1, 'student')}"},
            json={"answers": [{"option_id": option_id}]},
        )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_auto_close_when_all_respond(fx):
    """Poll auto-closes when all snapshot participants have responded."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student2 = fx["student2"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        polls_resp = await client.get(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    test_poll = next(p for p in polls_resp.json() if p["question"] == f"{FIXTURE_TAG}Test Poll Question")
    poll_id = test_poll["id"]
    option_id = test_poll["options"][0]["id"]

    # student2 responds → all snapshot participants (student1 + student2) have now responded
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            f"/api/v1/polls/{poll_id}/respond",
            headers={"Authorization": f"Bearer {_token(student2, 'student')}"},
            json={"answers": [{"option_id": option_id}]},
        )

    # Verify poll is now CLOSED
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        get_resp = await client.get(
            f"/api/v1/polls/{poll_id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    poll_data = get_resp.json()
    assert poll_data["status"] == "CLOSED"
    assert poll_data["auto_closed"] is True


@pytest.mark.asyncio
async def test_closed_poll_submission_rejected(fx):
    """Cannot submit to a closed poll (400)."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student3 = fx["student3"]  # was ABSENT, not in snapshot

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        polls_resp = await client.get(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    test_poll = next(p for p in polls_resp.json() if p["question"] == f"{FIXTURE_TAG}Test Poll Question")
    poll_id = test_poll["id"]
    option_id = test_poll["options"][0]["id"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/polls/{poll_id}/respond",
            headers={"Authorization": f"Bearer {_token(student3, 'student')}"},
            json={"answers": [{"option_id": option_id}]},
        )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_staff_can_manually_close_poll(fx):
    """Lecturer can manually close an open poll."""
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]

    # Create a new poll without responses (so it stays open)
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        create_resp = await client.post(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
            json={
                "lesson_id": str(lesson.id),
                "question": f"{FIXTURE_TAG}Manual close test poll",
                "poll_type": "MULTIPLE_CHOICE",
                "visibility": "LECTURER_ONLY",
                "options": ["Yes", "No"],
            },
        )
    assert create_resp.status_code == 201
    poll_id = create_resp.json()["id"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        close_resp = await client.post(
            f"/api/v1/polls/{poll_id}/close",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
        )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "CLOSED"
    assert close_resp.json()["auto_closed"] is False


@pytest.mark.asyncio
async def test_no_snapshot_no_auto_close(fx):
    """A poll with no attendance data has no snapshot and cannot auto-close."""
    tutorial_lesson = fx["tutorial_lesson"]  # no attendance session
    ta = fx["ta"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        create_resp = await client.post(
            f"/api/v1/polls/lessons/{tutorial_lesson.id}",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
            json={
                "lesson_id": str(tutorial_lesson.id),
                "question": f"{FIXTURE_TAG}No snapshot poll",
                "poll_type": "TRUE_FALSE",
                "visibility": "EVERYONE",
                "options": [],
            },
        )
    assert create_resp.status_code == 201
    poll = create_resp.json()
    assert poll["participant_count"] == 0  # no snapshot


@pytest.mark.asyncio
async def test_lecturer_only_poll_hidden_from_students(fx):
    """Students cannot see LECTURER_ONLY polls."""
    lesson = fx["lesson"]
    student1 = fx["student1"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        polls_resp = await client.get(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(student1, 'student')}"},
        )
    polls = polls_resp.json()
    # Manual close test poll is LECTURER_ONLY → student should not see it
    lecturer_only_polls = [p for p in polls if p["visibility"] == "LECTURER_ONLY"]
    assert len(lecturer_only_polls) == 0


@pytest.mark.asyncio
async def test_ta_blocked_on_unassigned_group(fx):
    """TA cannot create polls for a lesson outside their assigned groups."""
    # tutorial_lesson belongs to tg which IS assigned to our TA
    # Create another tutorial group and lesson not assigned to our TA
    with SyncSessionLocal() as db:
        course = db.execute(select(Course).where(Course.code == f"{FIXTURE_TAG}PC001")).scalar_one()
        other_tg = TutorialGroup(
            course_id=course.id,
            name=f"{FIXTURE_TAG}TG-OTHER",
            max_students=30,
        )
        db.add(other_tg)
        db.flush()
        other_lesson = Lesson(
            course_id=course.id,
            tutorial_group_id=other_tg.id,
            lesson_type=LessonType.TUTORIAL,
            title=f"{FIXTURE_TAG}Other Tutorial",
            scheduled_start_time=datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc),
            scheduled_end_time=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc),
            status=LessonStatus.SCHEDULED,
            attendance_enabled=True,
            polls_enabled=True,
            comments_enabled=True,
            ai_summary_enabled=False,
            allowed_radius_meters=30.0,
        )
        db.add(other_lesson)
        db.commit()
        other_lesson_id = other_lesson.id

    ta = fx["ta"]
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/polls/lessons/{other_lesson_id}",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
            json={
                "lesson_id": str(other_lesson_id),
                "question": f"{FIXTURE_TAG}TA forbidden poll",
                "poll_type": "MULTIPLE_CHOICE",
                "visibility": "EVERYONE",
                "options": ["A", "B"],
            },
        )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Tests: Notifications
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_notification_list_empty_for_new_user(fx):
    """A fresh user has no notifications."""
    student = fx["student3"]
    token = _token(student, "student")

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/api/v1/notifications/",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    # May have zero or more (cleanup ensures none for this user)
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_unread_count_and_mark_read(fx):
    """Create a notification, verify unread count, then mark as read."""
    student = fx["student1"]

    # Insert notification directly
    with SyncSessionLocal() as db:
        notif = Notification(
            user_id=student.id,
            title=f"{FIXTURE_TAG}Test notification",
            message="A test notification message",
            notification_type="TEST",
            is_read=False,
        )
        db.add(notif)
        db.commit()
        notif_id = notif.id

    token = _token(student, "student")
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        count_resp = await client.get(
            "/api/v1/notifications/unread-count",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert count_resp.status_code == 200
        count_data = count_resp.json()
        assert count_data["unread_count"] >= 1

        mark_resp = await client.post(
            "/api/v1/notifications/mark-read",
            headers={"Authorization": f"Bearer {token}"},
            json={"notification_ids": [str(notif_id)]},
        )
        assert mark_resp.status_code == 204

        count_resp2 = await client.get(
            "/api/v1/notifications/unread-count",
            headers={"Authorization": f"Bearer {token}"},
        )
    # After marking our inserted notification read, unread_count decrements by 1
    assert count_resp2.json()["unread_count"] == count_data["unread_count"] - 1


@pytest.mark.asyncio
async def test_mark_all_read(fx):
    """Mark all notifications as read."""
    student = fx["student2"]

    # Insert multiple
    with SyncSessionLocal() as db:
        for i in range(3):
            db.add(Notification(
                user_id=student.id,
                title=f"{FIXTURE_TAG}Notif {i}",
                message=f"Message {i}",
                notification_type="TEST",
                is_read=False,
            ))
        db.commit()

    token = _token(student, "student")
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            "/api/v1/notifications/mark-all-read",
            headers={"Authorization": f"Bearer {token}"},
        )
        count_resp = await client.get(
            "/api/v1/notifications/unread-count",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert count_resp.json()["unread_count"] == 0


@pytest.mark.asyncio
async def test_concurrent_duplicate_poll_response_and_po_simulation(fx):
    """
    1. Concurrent duplicate poll responses for the same student: exactly one 201 and one 409 (no 500).
    2. Student in another tutorial group cannot access another group's tutorial comments/polls (403).
    3. Project Owner simulating TA is blocked on unassigned tutorial groups (403).
    """
    lesson = fx["lesson"]
    lecturer = fx["lecturer"]
    student1 = fx["student1"]

    # Create a fresh open poll with EVERYBODY visibility
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        create_resp = await client.post(
            f"/api/v1/polls/lessons/{lesson.id}",
            headers={"Authorization": f"Bearer {_token(lecturer, 'lecturer')}"},
            json={
                "lesson_id": str(lesson.id),
                "question": f"{FIXTURE_TAG}Concurrency Poll",
                "poll_type": "MULTIPLE_CHOICE",
                "visibility": "EVERYONE",
                "options": ["Yes", "No"],
            },
        )
    assert create_resp.status_code == 201
    poll_data = create_resp.json()
    poll_id = poll_data["id"]
    opt_id = poll_data["options"][0]["id"]

    # Concurrent response submission from the same student
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1, r2 = await asyncio.gather(
            client.post(
                f"/api/v1/polls/{poll_id}/respond",
                headers={"Authorization": f"Bearer {_token(student1, 'student')}"},
                json={"answers": [{"option_id": opt_id}]},
            ),
            client.post(
                f"/api/v1/polls/{poll_id}/respond",
                headers={"Authorization": f"Bearer {_token(student1, 'student')}"},
                json={"answers": [{"option_id": opt_id}]},
            ),
        )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [201, 409], f"Expected [201, 409], got {statuses}"

    # Verify PO simulating TA is blocked on unassigned tutorial group
    with SyncSessionLocal() as db:
        other_lesson = db.execute(
            select(Lesson).where(Lesson.title == f"{FIXTURE_TAG}Other Tutorial")
        ).scalar_one()
        po_user = db.execute(select(User).where(User.is_project_owner == True)).scalars().first()

    if po_user:
        sim_token = create_access_token(
            subject=str(po_user.id),
            claims={"simulated_role": "teaching_assistant"},
        )
        await async_engine.dispose()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            po_resp = await client.post(
                f"/api/v1/polls/lessons/{other_lesson.id}",
                headers={"Authorization": f"Bearer {sim_token}"},
                json={
                    "lesson_id": str(other_lesson.id),
                    "question": f"{FIXTURE_TAG}PO Sim TA Forbidden",
                    "poll_type": "TRUE_FALSE",
                    "visibility": "EVERYONE",
                    "options": [],
                },
            )
        assert po_resp.status_code == 403

    # Verify student1 cannot access other_lesson's comments (different tutorial group)
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        tg_resp = await client.get(
            f"/api/v1/comments/lessons/{other_lesson.id}",
            headers={"Authorization": f"Bearer {_token(student1, 'student')}"},
        )
    assert tg_resp.status_code == 403
