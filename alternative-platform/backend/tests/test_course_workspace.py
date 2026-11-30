"""
Course Workspace backend authorization & integration tests.
Tests:
- Course membership authorization (403 for non-members)
- TA access strictly limited to assigned tutorial groups (no lectures by default)
- Student access to own course & tutorial group only
- Unauthorized roster access (403 for students; TA scoped to assigned group)
- Cross-course ID manipulation prevention
- Course and lesson settings permissions (PATCH)
- Project Owner simulated-role restrictions
"""
from datetime import datetime, timezone
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.security import create_access_token, get_password_hash
from app.db.session import SyncSessionLocal, async_engine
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
from app.models.auth import Role, User, UserRole
from app.models.polls_comments import Notification

CW_TAG = f"cw_{uuid.uuid4().hex}_"


def _token(user: User, role: str, simulated: bool = False) -> str:
    claims = {"simulated_role": role} if simulated else {"active_role": role}
    return create_access_token(subject=str(user.id), claims=claims)


def _create_cw_fixtures():
    with SyncSessionLocal() as db:
        db.expire_on_commit = False

        def mk_user(key: str, is_po: bool = False) -> User:
            u = User(
                email=f"{CW_TAG}{key}@test.ariel.ac.il",
                full_name=f"CW {key}",
                hashed_password=get_password_hash("Test1234!"),
                is_active=True,
                is_project_owner=is_po,
                university_id=f"cw_{key}",
            )
            db.add(u)
            return u

        lecturer = mk_user("lecturer")
        other_lecturer = mk_user("other_lecturer")
        ta = mk_user("ta")
        student_g1 = mk_user("student_g1")
        student_g2 = mk_user("student_g2")
        outsider = mk_user("outsider")
        db.flush()

        roles = {r.name: r for r in db.execute(select(Role)).scalars().all()}
        for u, rname in [
            (lecturer, "lecturer"),
            (other_lecturer, "lecturer"),
            (ta, "teaching_assistant"),
            (student_g1, "student"),
            (student_g2, "student"),
            (outsider, "student"),
        ]:
            if rname in roles:
                db.add(UserRole(user_id=u.id, role_id=roles[rname].id))
        db.flush()

        c1 = Course(code=f"{CW_TAG}C1", name="Workspace Course 1", academic_year="2026-A", is_active=True)
        c2 = Course(code=f"{CW_TAG}C2", name="Workspace Course 2", academic_year="2026-A", is_active=True)
        db.add_all([c1, c2])
        db.flush()

        tg1 = TutorialGroup(course_id=c1.id, name=f"{CW_TAG}TG1", max_students=30)
        tg2 = TutorialGroup(course_id=c1.id, name=f"{CW_TAG}TG2", max_students=30)
        tg_c2 = TutorialGroup(course_id=c2.id, name=f"{CW_TAG}TG_C2", max_students=30)
        db.add_all([tg1, tg2, tg_c2])
        db.flush()

        t_start = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
        t_end = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)

        l_lec = Lesson(
            course_id=c1.id, lesson_type=LessonType.LECTURE, title=f"{CW_TAG}Lecture",
            scheduled_start_time=t_start, scheduled_end_time=t_end, status=LessonStatus.SCHEDULED,
        )
        l_t1 = Lesson(
            course_id=c1.id, tutorial_group_id=tg1.id, lesson_type=LessonType.TUTORIAL,
            title=f"{CW_TAG}Tutorial 1", scheduled_start_time=t_start, scheduled_end_time=t_end,
            status=LessonStatus.SCHEDULED,
        )
        l_t2 = Lesson(
            course_id=c1.id, tutorial_group_id=tg2.id, lesson_type=LessonType.TUTORIAL,
            title=f"{CW_TAG}Tutorial 2", scheduled_start_time=t_start, scheduled_end_time=t_end,
            status=LessonStatus.SCHEDULED,
        )
        l_c2 = Lesson(
            course_id=c2.id, lesson_type=LessonType.LECTURE, title=f"{CW_TAG}Course 2 Lecture",
            scheduled_start_time=t_start, scheduled_end_time=t_end, status=LessonStatus.SCHEDULED,
        )
        db.add_all([l_lec, l_t1, l_t2, l_c2])
        db.flush()

        # Staff: lecturer -> c1, other_lecturer -> c2, ta -> tg1 ONLY
        db.add(CourseStaff(course_id=c1.id, user_id=lecturer.id, role_in_course="lecturer"))
        db.add(CourseStaff(course_id=c2.id, user_id=other_lecturer.id, role_in_course="lecturer"))
        db.add(TutorialGroupStaff(tutorial_group_id=tg1.id, user_id=ta.id, role_in_group="ta"))

        # Enrollments: student_g1 in c1/tg1, student_g2 in c1/tg2
        db.add(CourseEnrollment(course_id=c1.id, user_id=student_g1.id, current_tutorial_group_id=tg1.id, is_active=True))
        db.add(CourseEnrollment(course_id=c1.id, user_id=student_g2.id, current_tutorial_group_id=tg2.id, is_active=True))
        db.add(StudentTutorialGroupHistory(
            student_id=student_g1.id, course_id=c1.id, tutorial_group_id=tg1.id,
            start_date=datetime(2026, 9, 1, tzinfo=timezone.utc),
        ))
        db.add(StudentTutorialGroupHistory(
            student_id=student_g2.id, course_id=c1.id, tutorial_group_id=tg2.id,
            start_date=datetime(2026, 9, 1, tzinfo=timezone.utc),
        ))
        db.commit()

        return {
            "lecturer": lecturer,
            "other_lecturer": other_lecturer,
            "ta": ta,
            "student_g1": student_g1,
            "student_g2": student_g2,
            "outsider": outsider,
            "c1": c1,
            "c2": c2,
            "tg1": tg1,
            "tg2": tg2,
            "tg_c2": tg_c2,
            "l_lec": l_lec,
            "l_t1": l_t1,
            "l_t2": l_t2,
            "l_c2": l_c2,
        }


@pytest.fixture(scope="module")
def cw():
    data = _create_cw_fixtures()
    yield data


@pytest.mark.asyncio
async def test_course_membership_authorization(cw):
    """Non-members (outsiders and unassigned lecturers) get 403 on course lessons and staff."""
    c1 = cw["c1"]
    for user, role in [(cw["outsider"], "student"), (cw["other_lecturer"], "lecturer")]:
        await async_engine.dispose()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r1 = await client.get(
                f"/api/v1/academic/courses/{c1.id}/lessons",
                headers={"Authorization": f"Bearer {_token(user, role)}"},
            )
            r2 = await client.get(
                f"/api/v1/academic/courses/{c1.id}/staff",
                headers={"Authorization": f"Bearer {_token(user, role)}"},
            )
        assert r1.status_code == 403
        assert r2.status_code == 403


@pytest.mark.asyncio
async def test_ta_lessons_strictly_scoped_to_assigned_groups(cw):
    """TA only sees assigned tutorial group lessons — NOT lectures and NOT unassigned groups."""
    c1 = cw["c1"]
    ta = cw["ta"]
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
        )
    assert resp.status_code == 200
    titles = [l["title"] for l in resp.json()]
    assert titles == [f"{CW_TAG}Tutorial 1"], f"TA saw unexpected lessons: {titles}"


@pytest.mark.asyncio
async def test_student_lessons_scoped_to_own_tutorial_group(cw):
    """Student sees lectures + only their own tutorial group's tutorial lessons."""
    c1 = cw["c1"]
    s1 = cw["student_g1"]
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons",
            headers={"Authorization": f"Bearer {_token(s1, 'student')}"},
        )
    assert resp.status_code == 200
    titles = sorted(l["title"] for l in resp.json())
    assert titles == sorted([f"{CW_TAG}Lecture", f"{CW_TAG}Tutorial 1"])


@pytest.mark.asyncio
async def test_roster_access_control(cw):
    """Students are 403 on roster; TA only sees students in assigned tutorial group; Lecturer sees all."""
    c1 = cw["c1"]
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        s_resp = await client.get(
            f"/api/v1/academic/courses/{c1.id}/students",
            headers={"Authorization": f"Bearer {_token(cw['student_g1'], 'student')}"},
        )
        ta_resp = await client.get(
            f"/api/v1/academic/courses/{c1.id}/students",
            headers={"Authorization": f"Bearer {_token(cw['ta'], 'teaching_assistant')}"},
        )
        lec_resp = await client.get(
            f"/api/v1/academic/courses/{c1.id}/students",
            headers={"Authorization": f"Bearer {_token(cw['lecturer'], 'lecturer')}"},
        )
    assert s_resp.status_code == 403
    assert ta_resp.status_code == 200
    assert len(ta_resp.json()) == 1
    assert ta_resp.json()[0]["user_id"] == str(cw["student_g1"].id)
    assert lec_resp.status_code == 200
    assert len(lec_resp.json()) == 2


@pytest.mark.asyncio
async def test_cross_course_id_manipulation_blocked(cw):
    """Cross-course lesson/tutorial_group IDs are rejected (400/404)."""
    c1 = cw["c1"]
    l_c2 = cw["l_c2"]
    tg_c2 = cw["tg_c2"]
    lec = cw["lecturer"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Update lesson from c2 via c1 URL
        r_patch = await client.patch(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_c2.id}",
            headers={"Authorization": f"Bearer {_token(lec, 'lecturer')}"},
            json={"polls_enabled": False},
        )
        # 2. Create tutorial lesson in c1 referencing tg_c2 from c2
        r_create = await client.post(
            f"/api/v1/academic/courses/{c1.id}/lessons",
            headers={"Authorization": f"Bearer {_token(lec, 'lecturer')}"},
            json={
                "title": "Cross course spoof",
                "lesson_type": "TUTORIAL",
                "tutorial_group_id": str(tg_c2.id),
                "scheduled_start_time": "2026-12-11T10:00:00Z",
                "scheduled_end_time": "2026-12-11T12:00:00Z",
            },
        )
        # 3. Transfer student in c1 into tg_c2 from c2
        r_transfer = await client.post(
            "/api/v1/academic/tutorial-groups/transfer",
            headers={"Authorization": f"Bearer {_token(lec, 'lecturer')}"},
            json={
                "student_id": str(cw["student_g1"].id),
                "course_id": str(c1.id),
                "new_tutorial_group_id": str(tg_c2.id),
            },
        )
    assert r_patch.status_code == 404
    assert r_create.status_code == 400
    assert r_transfer.status_code == 400


@pytest.mark.asyncio
async def test_course_and_lesson_settings_permissions(cw):
    """Assigned Lecturer can update course & lesson settings; TA and Student get 403."""
    c1 = cw["c1"]
    l_lec = cw["l_lec"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # TA blocked
        r_ta = await client.patch(
            f"/api/v1/academic/courses/{c1.id}",
            headers={"Authorization": f"Bearer {_token(cw['ta'], 'teaching_assistant')}"},
            json={"description": "TA hijack"},
        )
        # Student blocked
        r_stu = await client.patch(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_lec.id}",
            headers={"Authorization": f"Bearer {_token(cw['student_g1'], 'student')}"},
            json={"polls_enabled": False},
        )
        # Lecturer allowed
        r_lec = await client.patch(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_lec.id}",
            headers={"Authorization": f"Bearer {_token(cw['lecturer'], 'lecturer')}"},
            json={"ai_summary_enabled": False},
        )
    assert r_ta.status_code == 403
    assert r_stu.status_code == 403
    assert r_lec.status_code == 200
    assert r_lec.json()["ai_summary_enabled"] is False


@pytest.mark.asyncio
async def test_project_owner_simulated_role_respects_course_permissions(cw):
    """Project Owner simulating TA or Lecturer on an unassigned course is blocked (403)."""
    c1 = cw["c1"]
    with SyncSessionLocal() as db:
        po = db.execute(select(User).where(User.is_project_owner == True)).scalars().first()

    if po:
        await async_engine.dispose()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_ta = await client.get(
                f"/api/v1/academic/courses/{c1.id}/lessons",
                headers={"Authorization": f"Bearer {_token(po, 'teaching_assistant', simulated=True)}"},
            )
            r_lec = await client.patch(
                f"/api/v1/academic/courses/{c1.id}",
                headers={"Authorization": f"Bearer {_token(po, 'lecturer', simulated=True)}"},
                json={"description": "PO sim hijack"},
            )
        assert r_ta.status_code == 403
        assert r_lec.status_code == 403


@pytest.mark.asyncio
async def test_student_and_ta_cannot_transfer_tutorial_group(cw):
    """Students (self or other) and TAs receive 403 when attempting tutorial group transfer."""
    c1 = cw["c1"]
    tg1 = cw["tg1"]
    tg2 = cw["tg2"]
    s1 = cw["student_g1"]
    s2 = cw["student_g2"]
    ta = cw["ta"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Student self-transfer attempt
        r_self = await client.post(
            "/api/v1/academic/tutorial-groups/transfer",
            headers={"Authorization": f"Bearer {_token(s1, 'student')}"},
            json={
                "student_id": str(s1.id),
                "course_id": str(c1.id),
                "new_tutorial_group_id": str(tg2.id),
            },
        )
        # Student transferring another student
        r_other = await client.post(
            "/api/v1/academic/tutorial-groups/transfer",
            headers={"Authorization": f"Bearer {_token(s1, 'student')}"},
            json={
                "student_id": str(s2.id),
                "course_id": str(c1.id),
                "new_tutorial_group_id": str(tg1.id),
            },
        )
        # TA transfer attempt
        r_ta = await client.post(
            "/api/v1/academic/tutorial-groups/transfer",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
            json={
                "student_id": str(s1.id),
                "course_id": str(c1.id),
                "new_tutorial_group_id": str(tg2.id),
            },
        )
    assert r_self.status_code == 403
    assert r_other.status_code == 403
    assert r_ta.status_code == 403


@pytest.mark.asyncio
async def test_authorized_transfer_preserves_history_and_records_auditor(cw):
    """Authorized lecturer transfer updates active group, preserves historical intervals, and records performer."""
    c1 = cw["c1"]
    tg1 = cw["tg1"]
    tg2 = cw["tg2"]
    s1 = cw["student_g1"]
    lec = cw["lecturer"]

    t_before = datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc)
    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_xfer = await client.post(
            "/api/v1/academic/tutorial-groups/transfer",
            headers={"Authorization": f"Bearer {_token(lec, 'lecturer')}"},
            json={
                "student_id": str(s1.id),
                "course_id": str(c1.id),
                "new_tutorial_group_id": str(tg2.id),
            },
        )
        assert r_xfer.status_code == 200
        body = r_xfer.json()
        assert body["previous_group_id"] == str(tg1.id)
        assert body["new_group_id"] == str(tg2.id)
        assert body["performed_by"] == str(lec.id)

        # Historical lesson time before transfer still resolves to tg1
        r_hist = await client.get(
            f"/api/v1/academic/students/{s1.id}/group-at-time",
            params={"course_id": str(c1.id), "lesson_time": t_before.isoformat()},
            headers={"Authorization": f"Bearer {_token(s1, 'student')}"},
        )
        assert r_hist.status_code == 200
        assert r_hist.json()["group_id"] == str(tg1.id)

        # Current enrollment reflects tg2
        r_my = await client.get(
            f"/api/v1/academic/courses/{c1.id}/my-enrollment",
            headers={"Authorization": f"Bearer {_token(s1, 'student')}"},
        )
        assert r_my.status_code == 200
        assert r_my.json()["current_tutorial_group_id"] == str(tg2.id)


@pytest.mark.asyncio
async def test_single_lesson_endpoint_authorization_and_my_enrollment(cw):
    """Single-lesson endpoint enforces TA/student scoping; my-enrollment returns 403 for outsiders."""
    c1 = cw["c1"]
    l_lec = cw["l_lec"]
    l_t1 = cw["l_t1"]
    l_t2 = cw["l_t2"]
    ta = cw["ta"]
    s2 = cw["student_g2"]
    outsider = cw["outsider"]

    await async_engine.dispose()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # TA blocked from lecture and unassigned tutorial, allowed on assigned tutorial
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_lec.id}",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
        )).status_code == 403
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_t2.id}",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
        )).status_code == 403
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_t1.id}",
            headers={"Authorization": f"Bearer {_token(ta, 'teaching_assistant')}"},
        )).status_code == 200

        # Student in tg2 blocked from tg1 tutorial, allowed on lecture and tg2 tutorial
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_t1.id}",
            headers={"Authorization": f"Bearer {_token(s2, 'student')}"},
        )).status_code == 403
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_lec.id}",
            headers={"Authorization": f"Bearer {_token(s2, 'student')}"},
        )).status_code == 200
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/lessons/{l_t2.id}",
            headers={"Authorization": f"Bearer {_token(s2, 'student')}"},
        )).status_code == 200

        # Outsider blocked from my-enrollment
        assert (await client.get(
            f"/api/v1/academic/courses/{c1.id}/my-enrollment",
            headers={"Authorization": f"Bearer {_token(outsider, 'student')}"},
        )).status_code == 403
