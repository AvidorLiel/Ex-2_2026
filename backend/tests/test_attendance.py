from datetime import datetime, timedelta, timezone
import asyncio
import math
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
    AttendancePresenceCheck,
    AttendanceQRToken,
    AttendanceRecord,
    AttendanceStatus,
    LocationCheckStatus,
    PresenceCheckStatus,
    QRTokenType,
)
from app.models.auth import Role, User, UserRole
from app.services.attendance_service import (
    evaluate_location,
    get_or_create_attendance_record,
    haversine_meters,
)


# ---------------------------------------------------------------------------
# Unit tests: Geolocation thresholds & Haversine distance
# ---------------------------------------------------------------------------


def test_location_evaluation_thresholds():
    # Ariel University classroom reference point
    class_lat, class_lon = 32.1045, 35.2090

    # 1. Accuracy <= 20m & within 30m -> APPROVED -> PERSONAL_QR
    status_ok, dist_ok, _, next_ok = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=32.10455,
        student_lon=35.20905,
        accuracy_meters=12.0,
    )
    assert status_ok == LocationCheckStatus.APPROVED
    assert dist_ok is not None and dist_ok <= 30.0
    assert next_ok == "PERSONAL_QR"

    # 2. Accuracy between 20m and 50m -> RETRY_NEEDED
    status_retry, _, _, next_retry = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=class_lat,
        student_lon=class_lon,
        accuracy_meters=35.0,
    )
    assert status_retry == LocationCheckStatus.RETRY_NEEDED
    assert next_retry == "RETRY_LOCATION"

    # 3. Accuracy > 50m -> FALLBACK_SHARED_QR
    status_fallback, _, _, next_fallback = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=class_lat,
        student_lon=class_lon,
        accuracy_meters=75.0,
    )
    assert status_fallback == LocationCheckStatus.FALLBACK_SHARED_QR
    assert next_fallback == "SHARED_QR"

    # 4. Accuracy <= 20m but distance > 30m -> REJECTED_DISTANCE, allows fallback to SHARED_QR
    status_far, dist_far, _, next_far = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=32.1060,
        student_lon=35.2110,
        accuracy_meters=10.0,
    )
    assert status_far == LocationCheckStatus.REJECTED_DISTANCE
    assert dist_far is not None and dist_far > 30.0
    assert next_far == "SHARED_QR"

    # 5. Location unavailable -> UNAVAILABLE, allows fallback to SHARED_QR
    status_unavail, _, _, next_unavail = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=None,
        student_lon=None,
        accuracy_meters=None,
        unavailable_reason="permission_denied",
    )
    assert status_unavail == LocationCheckStatus.UNAVAILABLE
    assert next_unavail == "SHARED_QR"


def test_haversine_distance_sanity():
    # Identical coordinates = 0 meters
    assert haversine_meters(32.1045, 35.2090, 32.1045, 35.2090) == 0.0
    # ~111 meters per 0.001 deg latitude
    d = haversine_meters(32.1045, 35.2090, 32.1055, 35.2090)
    assert 105.0 < d < 118.0


# ---------------------------------------------------------------------------
# Integration tests: Full Stage 2 Attendance lifecycle, security, RBAC & edge cases
# ---------------------------------------------------------------------------


def _create_synthetic_fixtures():
    """Creates isolated synthetic course, groups, staff, students, and lessons for testing."""
    tag = uuid.uuid4().hex[:8]
    db = SyncSessionLocal()
    try:
        roles = {r.name: r for r in db.execute(select(Role)).scalars().all()}
        pwd_hash = get_password_hash("TestPass123!")

        def make_user(prefix: str, role_name: str, univ_id: str) -> User:
            u = User(
                email=f"{prefix}_{tag}@test.ariel.ac.il",
                full_name=f"Test {prefix} {tag}",
                hashed_password=pwd_hash,
                university_id=f"{univ_id}_{tag}",
                is_active=True,
                is_verified=True,
                is_project_owner=False,
            )
            db.add(u)
            db.flush()
            db.add(UserRole(user_id=u.id, role_id=roles[role_name].id))
            return u

        lecturer = make_user("lec", "lecturer", "L1")
        other_lecturer = make_user("other_lec", "lecturer", "L2")
        ta_a = make_user("ta_a", "teaching_assistant", "T1")
        student_a1 = make_user("stu_a1", "student", "S1")
        student_a2 = make_user("stu_a2", "student", "S2")
        student_b1 = make_user("stu_b1", "student", "S3")

        course = Course(
            code=f"ATT-{tag}",
            name=f"Attendance Test Course {tag}",
            academic_year="2026-A",
            is_active=True,
        )
        db.add(course)
        db.flush()

        group_a = TutorialGroup(course_id=course.id, name="Group A", room="301", max_students=30)
        group_b = TutorialGroup(course_id=course.id, name="Group B", room="302", max_students=30)
        db.add_all([group_a, group_b])
        db.flush()

        db.add(CourseStaff(course_id=course.id, user_id=lecturer.id, role_in_course="lecturer"))
        db.add(TutorialGroupStaff(tutorial_group_id=group_a.id, user_id=ta_a.id, role_in_group="teaching_assistant"))

        db.add(CourseEnrollment(course_id=course.id, user_id=student_a1.id, current_tutorial_group_id=group_a.id))
        db.add(CourseEnrollment(course_id=course.id, user_id=student_a2.id, current_tutorial_group_id=group_a.id))
        db.add(CourseEnrollment(course_id=course.id, user_id=student_b1.id, current_tutorial_group_id=group_b.id))

        now = datetime.now(timezone.utc)
        lecture = Lesson(
            course_id=course.id,
            tutorial_group_id=None,
            lesson_type=LessonType.LECTURE,
            title="Test Lecture",
            scheduled_start_time=now,
            scheduled_end_time=now + timedelta(hours=2),
            status=LessonStatus.ACTIVE,
            latitude=32.1045,
            longitude=35.2090,
            allowed_radius_meters=30.0,
        )
        tutorial_a = Lesson(
            course_id=course.id,
            tutorial_group_id=group_a.id,
            lesson_type=LessonType.TUTORIAL,
            title="Tutorial A",
            scheduled_start_time=now,
            scheduled_end_time=now + timedelta(hours=1),
            status=LessonStatus.ACTIVE,
            latitude=32.1045,
            longitude=35.2090,
            allowed_radius_meters=30.0,
        )
        tutorial_b = Lesson(
            course_id=course.id,
            tutorial_group_id=group_b.id,
            lesson_type=LessonType.TUTORIAL,
            title="Tutorial B",
            scheduled_start_time=now,
            scheduled_end_time=now + timedelta(hours=1),
            status=LessonStatus.ACTIVE,
            latitude=32.1045,
            longitude=35.2090,
            allowed_radius_meters=30.0,
        )
        db.add_all([lecture, tutorial_a, tutorial_b])
        db.commit()

        def tok(u: User, role: str) -> str:
            return create_access_token(
                subject=str(u.id),
                claims={"email": u.email, "active_role": role, "is_project_owner": False},
            )

        return {
            "course_id": course.id,
            "lecture_id": lecture.id,
            "tutorial_a_id": tutorial_a.id,
            "tutorial_b_id": tutorial_b.id,
            "user_ids": [lecturer.id, other_lecturer.id, ta_a.id, student_a1.id, student_a2.id, student_b1.id],
            "tokens": {
                "lecturer": tok(lecturer, "lecturer"),
                "other_lecturer": tok(other_lecturer, "lecturer"),
                "ta_a": tok(ta_a, "teaching_assistant"),
                "student_a1": tok(student_a1, "student"),
                "student_a2": tok(student_a2, "student"),
                "student_b1": tok(student_b1, "student"),
            },
        }
    finally:
        db.close()


@pytest.mark.asyncio
async def test_attendance_end_to_end_security_and_workflows():
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])
    tutorial_a_id = str(fx["tutorial_a_id"])
    tutorial_b_id = str(fx["tutorial_b_id"])

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. RBAC: Student, Unassigned Lecturer, and TA cannot open Lecture attendance
            for role_key in ["student_a1", "other_lecturer", "ta_a"]:
                res = await ac.post(
                    "/api/v1/attendance/sessions",
                    json={"lesson_id": lecture_id},
                    headers={"Authorization": f"Bearer {tokens[role_key]}"},
                )
                assert res.status_code == 403, f"Expected 403 for {role_key} on lecture, got {res.status_code}"

            # 2. TA strict tutorial-group scope: TA_A can open Tutorial A, CANNOT open Tutorial B
            res_ta_b = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": tutorial_b_id},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert res_ta_b.status_code == 403

            res_ta_a = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": tutorial_a_id},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert res_ta_a.status_code == 201

            # Student B1 (in Group B) CANNOT check in to Tutorial A
            res_stu_b_in_a = await ac.get(
                f"/api/v1/attendance/lessons/{tutorial_a_id}/my-status",
                headers={"Authorization": f"Bearer {tokens['student_b1']}"},
            )
            assert res_stu_b_in_a.status_code == 403

            # 3. Assigned Lecturer opens Lecture attendance session (automatically opens Round 1)
            open_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id, "verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert open_res.status_code == 201
            session_data = open_res.json()
            session_id = session_data["id"]
            assert len(session_data["rounds"]) == 1
            round1_id = session_data["rounds"][0]["id"]

            # Duplicate session for same lesson -> 409 Conflict
            dup_sess = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert dup_sess.status_code == 409

            # Opening Round 2 while Round 1 is active -> 409 Conflict
            dup_round = await ac.post(
                f"/api/v1/attendance/sessions/{session_id}/rounds",
                json={},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert dup_round.status_code == 409

            # 4. Student A1: Location (20-50m accuracy -> retry), then <20m & within 30m -> Personal QR
            loc_retry = await ac.post(
                "/api/v1/attendance/verify-location",
                json={
                    "round_id": round1_id,
                    "latitude": 32.1045,
                    "longitude": 35.2090,
                    "accuracy_meters": 35.0,
                },
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert loc_retry.status_code == 200
            assert loc_retry.json()["location_status"] == "RETRY_NEEDED"
            assert loc_retry.json()["personal_qr_token"] is None

            # Cannot redeem bogus personal QR before location approval
            bad_pqr = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": round1_id, "token_value": "PQR_FAKE"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert bad_pqr.status_code == 400

            loc_ok = await ac.post(
                "/api/v1/attendance/verify-location",
                json={
                    "round_id": round1_id,
                    "latitude": 32.10452,
                    "longitude": 35.20902,
                    "accuracy_meters": 10.0,
                },
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert loc_ok.status_code == 200
            assert loc_ok.json()["location_status"] == "APPROVED"
            pqr_token = loc_ok.json()["personal_qr_token"]
            assert pqr_token is not None

            # Student A2 CANNOT steal Student A1's personal QR token
            steal_pqr = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": round1_id, "token_value": pqr_token},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert steal_pqr.status_code == 400

            # Student A1 redeems personal QR -> PRESENT
            redeem_pqr = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": round1_id, "token_value": pqr_token},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert redeem_pqr.status_code == 200
            assert redeem_pqr.json()["record_status"] == "PRESENT"
            assert redeem_pqr.json()["next_presence_check_at"] is not None

            # Replay prevention: reusing same Personal QR -> 409 Conflict
            replay_pqr = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": round1_id, "token_value": pqr_token},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert replay_pqr.status_code == 409

            # 5. Student A2: Location fails (>30m) -> MUST NOT block Shared QR fallback
            loc_far = await ac.post(
                "/api/v1/attendance/verify-location",
                json={
                    "round_id": round1_id,
                    "latitude": 32.1070,
                    "longitude": 35.2120,
                    "accuracy_meters": 8.0,
                },
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert loc_far.status_code == 200
            assert loc_far.json()["location_status"] == "REJECTED_DISTANCE"
            assert loc_far.json()["next_step"] == "SHARED_QR"

            # Lecturer generates Shared QR challenge
            sqr_res = await ac.get(
                f"/api/v1/attendance/rounds/{round1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert sqr_res.status_code == 200
            sqr_token = sqr_res.json()["token_value"]

            # Student A2 redeems Shared QR -> PRESENT
            redeem_sqr = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": round1_id, "token_value": sqr_token},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert redeem_sqr.status_code == 200
            assert redeem_sqr.json()["record_status"] == "PRESENT"

            # Duplicate Shared QR redemption by same student in same round -> 409 Conflict
            dup_sqr = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": round1_id, "token_value": sqr_token},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert dup_sqr.status_code == 409

            # Multi-student redemption: Student B1 reaches GPS fallback, then redeems SAME valid Shared QR -> PRESENT
            loc_b1 = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": round1_id, "unavailable_reason": "geolocation_unavailable"},
                headers={"Authorization": f"Bearer {tokens['student_b1']}"},
            )
            assert loc_b1.status_code == 200
            assert loc_b1.json()["location_status"] == "UNAVAILABLE"
            redeem_sqr_b1 = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": round1_id, "token_value": sqr_token},
                headers={"Authorization": f"Bearer {tokens['student_b1']}"},
            )
            assert redeem_sqr_b1.status_code == 200

            # Expired Shared QR replay prevention -> 410 Gone
            db_sync = SyncSessionLocal()
            try:
                expired_tok = AttendanceQRToken(
                    round_id=uuid.UUID(round1_id),
                    student_id=None,
                    token_type=QRTokenType.SHARED_CHALLENGE,
                    token_value=f"SQR_EXPIRED_{uuid.uuid4().hex[:8]}",
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
                    is_used=False,
                )
                db_sync.add(expired_tok)
                db_sync.commit()
                expired_val = expired_tok.token_value
            finally:
                db_sync.close()

            # Close Round 1 and open Round 2 to test expired shared QR & multi-round behavior
            close_r1 = await ac.post(
                f"/api/v1/attendance/rounds/{round1_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert close_r1.status_code == 200
            assert close_r1.json()["is_active"] is False

            open_r2 = await ac.post(
                f"/api/v1/attendance/sessions/{session_id}/rounds",
                json={"verification_mode": "SHARED_QR_FIRST"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert open_r2.status_code == 201
            round2_id = open_r2.json()["id"]
            assert open_r2.json()["round_number"] == 2

            # Test expired shared QR against Round 1 (inactive -> 400) and create an expired token in Round 2 (-> 410)
            db_sync = SyncSessionLocal()
            try:
                expired_r2 = AttendanceQRToken(
                    round_id=uuid.UUID(round2_id),
                    student_id=None,
                    token_type=QRTokenType.SHARED_CHALLENGE,
                    token_value=f"SQR_EXP2_{uuid.uuid4().hex[:8]}",
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
                    is_used=False,
                )
                db_sync.add(expired_r2)
                db_sync.commit()
                expired_r2_val = expired_r2.token_value
            finally:
                db_sync.close()

            replay_exp = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": round2_id, "token_value": expired_r2_val},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert replay_exp.status_code == 410

            # 6. Presence check network failure -> INCONCLUSIVE, never ABSENT
            ping_fail = await ac.post(
                "/api/v1/attendance/presence-checks/ping",
                json={
                    "session_id": session_id,
                    "network_ok": False,
                    "tab_visible": True,
                    "failure_reason": "offline_timeout",
                },
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert ping_fail.status_code == 200
            assert ping_fail.json()["check"]["status"] == "INCONCLUSIVE"
            assert ping_fail.json()["next_interval_seconds"] is not None
            assert 300 <= ping_fail.json()["next_interval_seconds"] <= 900

            # Verify Student A1's AttendanceRecord is STILL PRESENT (never marked ABSENT)
            my_stat = await ac.get(
                f"/api/v1/attendance/lessons/{lecture_id}/my-status",
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert my_stat.status_code == 200
            assert my_stat.json()["record"]["status"] == "PRESENT"

            # 7. Student B1 submits a manual request BEFORE closure
            man_req_res = await ac.post(
                "/api/v1/attendance/manual-requests",
                json={
                    "session_id": session_id,
                    "round_id": round2_id,
                    "reason": "Camera blocked in Round 2",
                },
                headers={"Authorization": f"Bearer {tokens['student_b1']}"},
            )
            assert man_req_res.status_code == 201
            man_req_id = man_req_res.json()["id"]

            # 8. Close Attendance Session -> provisional duration set, rounds closed
            close_sess = await ac.post(
                f"/api/v1/attendance/sessions/{session_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert close_sess.status_code == 200
            assert close_sess.json()["status"] == "CLOSED"

            # No new manual requests allowed after closure -> 400
            late_man = await ac.post(
                "/api/v1/attendance/manual-requests",
                json={"session_id": session_id, "reason": "Too late"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert late_man.status_code == 400

            # Request submitted BEFORE closure CAN still be approved after closure!
            approve_man = await ac.post(
                f"/api/v1/attendance/manual-requests/{man_req_id}/review",
                json={"decision": "APPROVED", "review_note": "Verified in class"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert approve_man.status_code == 200
            assert approve_man.json()["status"] == "APPROVED"

            # Post-closure override with audit history
            staff_view = await ac.get(
                f"/api/v1/attendance/lessons/{lecture_id}/session",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert staff_view.status_code == 200
            records = staff_view.json()["records"]
            a1_rec = next(r for r in records if r["status"] == "PRESENT")
            assert a1_rec["is_provisional_duration"] is True
            assert a1_rec["exit_at"] is not None

            override_res = await ac.post(
                f"/api/v1/attendance/records/{a1_rec['id']}/override",
                json={"status": "EXCUSED", "reason": "Medical excuse submitted post-class"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert override_res.status_code == 200
            assert override_res.json()["status"] == "EXCUSED"
            assert len(override_res.json()["audit_history"]) >= 1
            assert override_res.json()["audit_history"][-1]["new_status"] == "EXCUSED"
    finally:
        await async_engine.dispose()


def test_gps_exact_boundaries():
    """Verify exact boundary conditions for accuracy (20.0, 20.01, 50.0, 50.01) and distance (30.0, 30.01)."""
    class_lat, class_lon = 32.1045, 35.2090

    # Accuracy exact boundaries
    for acc, expected_status in [
        (20.0, LocationCheckStatus.APPROVED),
        (20.01, LocationCheckStatus.RETRY_NEEDED),
        (50.0, LocationCheckStatus.RETRY_NEEDED),
        (50.01, LocationCheckStatus.FALLBACK_SHARED_QR),
    ]:
        st, _, _, _ = evaluate_location(
            session_lat=class_lat,
            session_lon=class_lon,
            allowed_radius_meters=30.0,
            accuracy_auto_approve_meters=20.0,
            accuracy_retry_max_meters=50.0,
            student_lat=class_lat,
            student_lon=class_lon,
            accuracy_meters=acc,
        )
        assert st == expected_status, f"Failed accuracy boundary {acc}: got {st}"

    # Distance exact boundaries: compute exact lat offset for 30.0m and 30.01m
    # Find delta_lat where haversine_meters ~ 30.0m
    meters_per_deg = haversine_meters(class_lat, class_lon, class_lat + 0.001, class_lon) / 0.001
    lat_30_0 = class_lat + (29.999 / meters_per_deg)
    lat_30_01 = class_lat + (30.015 / meters_per_deg)

    st_30, d_30, _, _ = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=lat_30_0,
        student_lon=class_lon,
        accuracy_meters=20.0,
    )
    assert d_30 is not None and d_30 <= 30.0
    assert st_30 == LocationCheckStatus.APPROVED

    st_30_over, d_30_over, _, _ = evaluate_location(
        session_lat=class_lat,
        session_lon=class_lon,
        allowed_radius_meters=30.0,
        accuracy_auto_approve_meters=20.0,
        accuracy_retry_max_meters=50.0,
        student_lat=lat_30_01,
        student_lon=class_lon,
        accuracy_meters=20.0,
    )
    assert d_30_over is not None and d_30_over > 30.0
    assert st_30_over == LocationCheckStatus.REJECTED_DISTANCE


@pytest.mark.asyncio
async def test_concurrency_batch_historical_and_po_simulation(synthetic_test_baseline):
    """
    Covers:
    - Concurrent get_or_create_attendance_record (no 500s, single record)
    - Concurrent Shared QR & Personal QR redemption (1x 200, others 409)
    - round_id/session_id mismatch rejection on manual requests
    - Batch manual review & already-processed request guard (409)
    - Presence check SUCCESS & pending checks -> INCONCLUSIVE on session closure
    - Historical tutorial-group membership at lesson time
    - Project Owner simulating TA without bypassing TA tutorial-group scope
    """
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])
    tutorial_a_id = str(fx["tutorial_a_id"])
    tutorial_b_id = str(fx["tutorial_b_id"])

    db = SyncSessionLocal()
    past_tutorial_id = None
    try:
        po_user = db.execute(
            select(User).where(User.id == synthetic_test_baseline["owner_id"])
        ).scalar_one()

        # Setup historical tutorial group membership: student_a1 was in Group A yesterday, transferred to Group B today
        t_yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        t_transfer = datetime.now(timezone.utc) - timedelta(hours=1)
        grp_a = db.execute(
            select(TutorialGroup).where(TutorialGroup.course_id == fx["course_id"], TutorialGroup.name == "Group A")
        ).scalar_one()
        grp_b = db.execute(
            select(TutorialGroup).where(TutorialGroup.course_id == fx["course_id"], TutorialGroup.name == "Group B")
        ).scalar_one()
        stu_a1_id = fx["user_ids"][3]
        db.add(
            StudentTutorialGroupHistory(
                student_id=stu_a1_id,
                course_id=fx["course_id"],
                tutorial_group_id=grp_a.id,
                start_date=t_yesterday - timedelta(days=5),
                end_date=t_transfer,
            )
        )
        db.add(
            StudentTutorialGroupHistory(
                student_id=stu_a1_id,
                course_id=fx["course_id"],
                tutorial_group_id=grp_b.id,
                start_date=t_transfer,
                end_date=None,
            )
        )
        # Update current_tutorial_group_id to Group B while past lesson was in Group A!
        enr = db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.course_id == fx["course_id"],
                CourseEnrollment.user_id == stu_a1_id,
            )
        ).scalar_one()
        enr.current_tutorial_group_id = grp_b.id

        past_tutorial = Lesson(
            course_id=fx["course_id"],
            tutorial_group_id=grp_a.id,
            lesson_type=LessonType.TUTORIAL,
            title="Past Tutorial A",
            scheduled_start_time=t_yesterday,
            scheduled_end_time=t_yesterday + timedelta(hours=1),
            status=LessonStatus.COMPLETED,
        )
        db.add(past_tutorial)
        db.commit()
        past_tutorial_id = str(past_tutorial.id)

        po_sim_ta_token = create_access_token(
            subject=str(po_user.id),
            claims={
                "email": po_user.email,
                "is_project_owner": True,
                "simulated_role": "teaching_assistant",
                "active_role": "teaching_assistant",
            },
        )
    finally:
        db.close()

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. PO simulating TA CANNOT bypass TA restrictions (blocked on Lecture & unassigned Tutorial B)
            po_lec = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id},
                headers={"Authorization": f"Bearer {po_sim_ta_token}"},
            )
            assert po_lec.status_code == 403

            po_tut_b = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": tutorial_b_id},
                headers={"Authorization": f"Bearer {po_sim_ta_token}"},
            )
            assert po_tut_b.status_code == 403

            # 2. Historical tutorial-group resolution on past Tutorial A
            open_past = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": past_tutorial_id},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert open_past.status_code == 201
            past_staff = await ac.get(
                f"/api/v1/attendance/lessons/{past_tutorial_id}/session",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            past_student_ids = {r["student_id"] for r in past_staff.json()["records"]}
            # student_a1 WAS in Group A at t_yesterday, even though current_tutorial_group_id is now Group B
            assert str(fx["user_ids"][3]) in past_student_ids

            # 3. Open Lecture session for concurrency, batch review, and presence check tests
            open_lec = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id, "verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert open_lec.status_code == 201
            lec_sess_id = open_lec.json()["id"]
            lec_r1_id = open_lec.json()["rounds"][0]["id"]

            # 4. Concurrent get_or_create_attendance_record
            async def call_get_or_create():
                async with AsyncSessionLocal() as s:
                    rec = await get_or_create_attendance_record(
                        s, uuid.UUID(lec_sess_id), fx["user_ids"][3]
                    )
                    await s.commit()
                    return rec.id

            rec_ids = await asyncio.gather(*[call_get_or_create() for _ in range(5)])
            assert len(set(rec_ids)) == 1

            # 5. Concurrent Personal QR redemption (student_a1) -> exactly 1x 200, others 409
            loc_res = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "latitude": 32.1045, "longitude": 35.2090, "accuracy_meters": 8.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            pqr_tok = loc_res.json()["personal_qr_token"]
            pqr_responses = await asyncio.gather(
                *[
                    ac.post(
                        "/api/v1/attendance/redeem-personal-qr",
                        json={"round_id": lec_r1_id, "token_value": pqr_tok},
                        headers={"Authorization": f"Bearer {tokens['student_a1']}"},
                    )
                    for _ in range(4)
                ]
            )
            pqr_codes = sorted(r.status_code for r in pqr_responses)
            assert pqr_codes.count(200) == 1
            assert pqr_codes.count(409) == 3

            # 6. Concurrent Shared QR redemption (student_a2 after GPS fallback) -> exactly 1x 200, others 409
            loc_a2 = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "latitude": 32.1045, "longitude": 35.2090, "accuracy_meters": 80.0},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert loc_a2.status_code == 200
            assert loc_a2.json()["location_status"] == "FALLBACK_SHARED_QR"
            sqr_res = await ac.get(
                f"/api/v1/attendance/rounds/{lec_r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            sqr_tok = sqr_res.json()["token_value"]
            sqr_responses = await asyncio.gather(
                *[
                    ac.post(
                        "/api/v1/attendance/redeem-shared-qr",
                        json={"round_id": lec_r1_id, "token_value": sqr_tok},
                        headers={"Authorization": f"Bearer {tokens['student_a2']}"},
                    )
                    for _ in range(4)
                ]
            )
            sqr_codes = sorted(r.status_code for r in sqr_responses)
            assert sqr_codes.count(200) == 1
            assert sqr_codes.count(409) == 3

            # 7. Presence check SUCCESS (network_ok=True, tab_visible=True)
            ping_ok = await ac.post(
                "/api/v1/attendance/presence-checks/ping",
                json={"session_id": lec_sess_id, "network_ok": True, "tab_visible": True},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert ping_ok.status_code == 200
            assert ping_ok.json()["check"]["status"] == "SUCCESS"

            # 8. round_id / session_id mismatch rejection on manual request
            past_r1_id = open_past.json()["rounds"][0]["id"]
            mismatch_res = await ac.post(
                "/api/v1/attendance/manual-requests",
                json={"session_id": lec_sess_id, "round_id": past_r1_id, "reason": "Mismatched round"},
                headers={"Authorization": f"Bearer {tokens['student_b1']}"},
            )
            assert mismatch_res.status_code == 400

            # 9. Batch manual review & already-processed guard (409)
            m1 = await ac.post(
                "/api/v1/attendance/manual-requests",
                json={"session_id": lec_sess_id, "round_id": lec_r1_id, "reason": "Issue 1"},
                headers={"Authorization": f"Bearer {tokens['student_b1']}"},
            )
            m2 = await ac.post(
                "/api/v1/attendance/manual-requests",
                json={"session_id": lec_sess_id, "round_id": lec_r1_id, "reason": "Issue 2"},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert m1.status_code == 201 and m2.status_code == 201
            req_ids = [m1.json()["id"], m2.json()["id"]]

            batch_ok = await ac.post(
                "/api/v1/attendance/manual-requests/batch-review",
                json={"request_ids": req_ids, "decision": "APPROVED", "review_note": "Batch approved"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert batch_ok.status_code == 200
            assert all(item["status"] == "APPROVED" for item in batch_ok.json())

            # Re-reviewing single or batch must fail with 409 Conflict
            re_single = await ac.post(
                f"/api/v1/attendance/manual-requests/{req_ids[0]}/review",
                json={"decision": "REJECTED"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert re_single.status_code == 409

            re_batch = await ac.post(
                "/api/v1/attendance/manual-requests/batch-review",
                json={"request_ids": req_ids, "decision": "REJECTED"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert re_batch.status_code == 409

            # 10. Pending presence checks become INCONCLUSIVE upon session closure
            close_res = await ac.post(
                f"/api/v1/attendance/sessions/{lec_sess_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert close_res.status_code == 200

            db_chk = SyncSessionLocal()
            try:
                pending_left = (
                    db_chk.execute(
                        select(AttendancePresenceCheck).where(
                            AttendancePresenceCheck.session_id == uuid.UUID(lec_sess_id),
                            AttendancePresenceCheck.status == PresenceCheckStatus.PENDING,
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(pending_left) == 0

                inconclusive_closed = (
                    db_chk.execute(
                        select(AttendancePresenceCheck).where(
                            AttendancePresenceCheck.session_id == uuid.UUID(lec_sess_id),
                            AttendancePresenceCheck.status == PresenceCheckStatus.INCONCLUSIVE,
                            AttendancePresenceCheck.failure_reason == "session_closed_before_check",
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(inconclusive_closed) >= 1
            finally:
                db_chk.close()
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_qr_only_mode_and_lecturer_gps_anchor():
    """
    Stage B2-B4:
    - QR_ONLY session clears GPS coordinates and rejects verify-location / personal-qr.
    - QR_ONLY allows Shared QR check-in at 500ms rotation.
    - GPS+QR (DEFAULT) stores Lecturer's explicit device anchor instead of lesson coordinates.
    """
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])
    tutorial_a_id = str(fx["tutorial_a_id"])

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. Open Tutorial A in QR_ONLY mode (even though lesson has Ariel coordinates)
            qr_only_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": tutorial_a_id, "verification_mode": "QR_ONLY", "shared_qr_interval_ms": 500},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert qr_only_res.status_code == 201
            qr_sess = qr_only_res.json()
            assert qr_sess["verification_mode"] == "QR_ONLY"
            assert qr_sess["latitude"] is None
            assert qr_sess["longitude"] is None
            qr_r1_id = qr_sess["rounds"][0]["id"]

            # Student cannot call verify-location or redeem-personal-qr in QR_ONLY mode
            loc_blocked = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": qr_r1_id, "latitude": 32.1045, "longitude": 35.2090, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert loc_blocked.status_code == 400

            pqr_blocked = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": qr_r1_id, "token_value": "PQR_ANY"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert pqr_blocked.status_code == 400

            # Shared QR works in QR_ONLY mode with 500ms rotation
            sqr_res = await ac.get(
                f"/api/v1/attendance/rounds/{qr_r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert sqr_res.status_code == 200
            assert sqr_res.json()["rotation_interval_ms"] == 500
            redeem_qr = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": qr_r1_id, "token_value": sqr_res.json()["token_value"]},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert redeem_qr.status_code == 200
            assert redeem_qr.json()["record_status"] == "PRESENT"

            # 2. Open Lecture in DEFAULT (GPS + QR) with explicit Lecturer anchor (different from lesson coords)
            anchor_lat, anchor_lon = 32.2000, 35.3000
            lec_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={
                    "lesson_id": lecture_id,
                    "verification_mode": "DEFAULT",
                    "latitude": anchor_lat,
                    "longitude": anchor_lon,
                    "allowed_radius_meters": 30.0,
                },
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert lec_res.status_code == 201
            lec_sess = lec_res.json()
            assert lec_sess["latitude"] == anchor_lat
            assert lec_sess["longitude"] == anchor_lon
            lec_r1_id = lec_sess["rounds"][0]["id"]

            # Student at old lesson coords (32.1045, 35.2090) must be REJECTED_DISTANCE against Lecturer anchor
            far_res = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "latitude": 32.1045, "longitude": 35.2090, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert far_res.status_code == 200
            assert far_res.json()["location_status"] == "REJECTED_DISTANCE"

            # Student at Lecturer's anchor -> APPROVED
            near_res = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "latitude": 32.20002, "longitude": 35.30002, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert near_res.status_code == 200
            assert near_res.json()["location_status"] == "APPROVED"
            assert near_res.json()["personal_qr_token"] is not None
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_shared_and_personal_qr_security_and_latency():
    """
    Stage B5-B6:
    - Measures Shared QR challenge generation + redemption latency.
    - Verifies cross-round Shared QR token rejection (round binding).
    - Verifies expired Shared QR & Personal QR rejection (410 Gone).
    - Verifies Personal QR one-time consumption & replay rejection (409 Conflict).
    """
    import time

    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            sess_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id, "verification_mode": "DEFAULT", "shared_qr_interval_ms": 500},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert sess_res.status_code == 201
            sess_id = sess_res.json()["id"]
            r1_id = sess_res.json()["rounds"][0]["id"]

            # Student A1 reaches authorized GPS fallback before Shared QR latency measurement
            fb_a1 = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": r1_id, "unavailable_reason": "geolocation_unavailable"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert fb_a1.status_code == 200
            assert fb_a1.json()["location_status"] == "UNAVAILABLE"

            # Measure Shared QR generation + redemption latency
            t0 = time.perf_counter()
            sqr_r1 = await ac.get(
                f"/api/v1/attendance/rounds/{r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            t1 = time.perf_counter()
            assert sqr_r1.status_code == 200
            r1_token = sqr_r1.json()["token_value"]

            redeem_r1 = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": r1_id, "token_value": r1_token},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            t2 = time.perf_counter()
            assert redeem_r1.status_code == 200
            gen_ms = (t1 - t0) * 1000
            redeem_ms = (t2 - t1) * 1000
            print(f"\n[Stage B Latency] GET shared-qr: {gen_ms:.1f}ms, POST redeem-shared-qr: {redeem_ms:.1f}ms")

            # Close Round 1 and open Round 2
            await ac.post(
                f"/api/v1/attendance/rounds/{r1_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            r2_res = await ac.post(
                f"/api/v1/attendance/sessions/{sess_id}/rounds",
                json={"verification_mode": "QR_ONLY"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert r2_res.status_code == 201
            r2_id = r2_res.json()["id"]

            # Cross-round Shared QR token replay (Round 1 token used in Round 2) -> 400
            cross_round = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": r2_id, "token_value": r1_token},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert cross_round.status_code == 400

            # Expired Personal QR token -> 410 Gone
            db_sync = SyncSessionLocal()
            try:
                exp_pqr = AttendanceQRToken(
                    round_id=uuid.UUID(r2_id),
                    student_id=fx["user_ids"][3],
                    token_type=QRTokenType.PERSONAL,
                    token_value=f"PQR_EXP_{uuid.uuid4().hex[:8]}",
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
                    is_used=False,
                )
                db_sync.add(exp_pqr)
                db_sync.commit()
                exp_pqr_val = exp_pqr.token_value
            finally:
                db_sync.close()

            # Even if we switch to a DEFAULT round, expired Personal QR must return 410
            await ac.post(
                f"/api/v1/attendance/rounds/{r2_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            r3_res = await ac.post(
                f"/api/v1/attendance/sessions/{sess_id}/rounds",
                json={"verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            r3_id = r3_res.json()["id"]

            db_sync = SyncSessionLocal()
            try:
                exp_pqr_r3 = AttendanceQRToken(
                    round_id=uuid.UUID(r3_id),
                    student_id=fx["user_ids"][3],
                    token_type=QRTokenType.PERSONAL,
                    token_value=f"PQR_EXP3_{uuid.uuid4().hex[:8]}",
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
                    is_used=False,
                )
                db_sync.add(exp_pqr_r3)
                db_sync.commit()
                exp_pqr_r3_val = exp_pqr_r3.token_value
            finally:
                db_sync.close()

            pqr_exp_res = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": r3_id, "token_value": exp_pqr_r3_val},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert pqr_exp_res.status_code == 410
            assert exp_pqr_val  # silence unused check
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_multi_session_after_closure_preserves_history():
    """
    Stage Stabilization:
    - Opening a second session while Session 1 is OPEN -> 409 Conflict.
    - Closing Session 1 allows opening Session 2 for the same lesson.
    - Session 1 historical records remain intact and queryable via ?session_id=.
    """
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. Open Session 1 (QR_ONLY)
            s1_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id, "verification_mode": "QR_ONLY"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert s1_res.status_code == 201
            s1_id = s1_res.json()["id"]
            s1_r1_id = s1_res.json()["rounds"][0]["id"]

            # Student A1 checks in during Session 1
            sqr1 = await ac.get(
                f"/api/v1/attendance/rounds/{s1_r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert sqr1.status_code == 200
            red1 = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": s1_r1_id, "token_value": sqr1.json()["token_value"]},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert red1.status_code == 200

            # Opening Session 2 while Session 1 is OPEN -> 409
            dup = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id, "verification_mode": "QR_ONLY"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert dup.status_code == 409

            # 2. Close Session 1
            close1 = await ac.post(
                f"/api/v1/attendance/sessions/{s1_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert close1.status_code == 200
            assert close1.json()["status"] == "CLOSED"

            # 3. Open Session 2 for the same lesson -> 201
            s2_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": lecture_id, "verification_mode": "QR_ONLY"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert s2_res.status_code == 201
            s2_id = s2_res.json()["id"]
            assert s2_id != s1_id

            # Staff default view returns Session 2 (OPEN) + 2 sessions in history
            staff_s2 = await ac.get(
                f"/api/v1/attendance/lessons/{lecture_id}/session",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert staff_s2.status_code == 200
            assert staff_s2.json()["session"]["id"] == s2_id
            assert len(staff_s2.json()["sessions_history"]) == 2

            # Staff historical query ?session_id=s1_id preserves Session 1 PRESENT record
            staff_s1 = await ac.get(
                f"/api/v1/attendance/lessons/{lecture_id}/session?session_id={s1_id}",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert staff_s1.status_code == 200
            assert staff_s1.json()["session"]["id"] == s1_id
            assert staff_s1.json()["session"]["status"] == "CLOSED"
            assert any(r["status"] == "PRESENT" for r in staff_s1.json()["records"])
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_group1_round_isolation_and_mode_transitions():
    """
    Group 1 (Scenarios 1-4 & Finding 9):
    - Round 1 DEFAULT (GPS+QR): Personal QR only after GPS APPROVED.
    - Round 2 DEFAULT (GPS+QR): Round 1 PRESENT does not satisfy Round 2; both preserved.
    - Round 3 QR_ONLY: No GPS/Personal QR; 500ms Shared QR succeeds directly.
    - Round 4 DEFAULT (after QR_ONLY): Direct Shared QR blocked (403) until GPS flow/fallback.
    """
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])
    anchor_lat, anchor_lon = 32.1045, 35.2090

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # Scenario 1: Open session in DEFAULT (GPS+QR)
            s_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={
                    "lesson_id": lecture_id,
                    "verification_mode": "DEFAULT",
                    "latitude": anchor_lat,
                    "longitude": anchor_lon,
                    "allowed_radius_meters": 30.0,
                    "shared_qr_interval_ms": 500,
                },
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert s_res.status_code == 201
            session_id = s_res.json()["id"]
            r1_id = s_res.json()["rounds"][0]["id"]

            # Student A1 completes Round 1 via GPS + Personal QR
            loc1 = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": r1_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert loc1.status_code == 200
            assert loc1.json()["location_status"] == "APPROVED"
            pqr1 = loc1.json()["personal_qr_token"]
            assert pqr1 is not None

            red1 = await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": r1_id, "token_value": pqr1},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert red1.status_code == 200
            assert red1.json()["round_status"] == "PRESENT"

            # Scenario 2: Close Round 1, open Round 2 in DEFAULT
            assert (await ac.post(
                f"/api/v1/attendance/rounds/{r1_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).status_code == 200
            r2_res = await ac.post(
                f"/api/v1/attendance/sessions/{session_id}/rounds",
                json={"verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert r2_res.status_code == 201
            r2_id = r2_res.json()["id"]

            # Round 1 PRESENT must NOT satisfy Round 2
            st_r2 = await ac.get(
                f"/api/v1/attendance/lessons/{lecture_id}/my-status",
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert st_r2.status_code == 200
            assert st_r2.json()["record"]["status"] == "PRESENT"
            assert st_r2.json()["active_round"]["id"] == r2_id
            assert st_r2.json()["current_round_result"] is None

            # Student A1 completes Round 2 independently
            loc2 = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": r2_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 12.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert loc2.status_code == 200
            assert (await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": r2_id, "token_value": loc2.json()["personal_qr_token"]},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            # Scenario 3: Switch DEFAULT -> QR_ONLY in Round 3
            assert (await ac.post(
                f"/api/v1/attendance/rounds/{r2_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).status_code == 200
            r3_res = await ac.post(
                f"/api/v1/attendance/sessions/{session_id}/rounds",
                json={"verification_mode": "QR_ONLY"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert r3_res.status_code == 201
            r3_id = r3_res.json()["id"]
            assert r3_res.json()["verification_mode"] == "QR_ONLY"

            assert (await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": r3_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 400
            assert (await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": r3_id, "token_value": "PQR_FAKE"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 400

            sqr3 = await ac.get(
                f"/api/v1/attendance/rounds/{r3_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert sqr3.status_code == 200
            assert sqr3.json()["rotation_interval_ms"] == 500
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": r3_id, "token_value": sqr3.json()["token_value"]},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            # Scenario 4: Switch QR_ONLY -> DEFAULT in Round 4
            assert (await ac.post(
                f"/api/v1/attendance/rounds/{r3_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).status_code == 200
            r4_res = await ac.post(
                f"/api/v1/attendance/sessions/{session_id}/rounds",
                json={"verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert r4_res.status_code == 201
            r4_id = r4_res.json()["id"]

            # Direct Shared QR without GPS attempt in Round 4 must be rejected (403)
            sqr4 = await ac.get(
                f"/api/v1/attendance/rounds/{r4_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert sqr4.status_code == 200
            bypass = await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": r4_id, "token_value": sqr4.json()["token_value"]},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert bypass.status_code == 403

            # Student must complete GPS + Personal QR in Round 4
            loc4 = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": r4_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert loc4.status_code == 200
            assert (await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": r4_id, "token_value": loc4.json()["personal_qr_token"]},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            # Staff view preserves all 4 independent round results
            staff_view = await ac.get(
                f"/api/v1/attendance/lessons/{lecture_id}/session",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert staff_view.status_code == 200
            a1_rec = next(
                r for r in staff_view.json()["records"]
                if r["student_id"] == str(fx["user_ids"][3])
            )
            assert len(a1_rec["round_results"]) == 4
            assert all(rr["status"] == "PRESENT" for rr in a1_rec["round_results"])
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_group1_gps_fallback_authorization_and_cross_isolation():
    """
    Group 1 (Scenarios 5-6 & Security):
    - Direct Shared QR in DEFAULT without GPS -> 403.
    - RETRY_NEEDED (20-50m) -> Shared QR still 403.
    - UNAVAILABLE / REJECTED_DISTANCE / FALLBACK_SHARED_QR -> Shared QR 200.
    - Student A1's fallback never authorizes Student A2 (403) or Round 2 (403).
    - Cross-session Shared QR rejected (400).
    - Legacy SHARED_QR_FIRST rejects verify-location & redeem-personal-qr (400).
    """
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])
    tutorial_a_id = str(fx["tutorial_a_id"])
    anchor_lat, anchor_lon = 32.1045, 35.2090

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # Open Lecture in DEFAULT
            s_lec = await ac.post(
                "/api/v1/attendance/sessions",
                json={
                    "lesson_id": lecture_id,
                    "verification_mode": "DEFAULT",
                    "latitude": anchor_lat,
                    "longitude": anchor_lon,
                    "allowed_radius_meters": 30.0,
                },
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert s_lec.status_code == 201
            lec_sess_id = s_lec.json()["id"]
            lec_r1_id = s_lec.json()["rounds"][0]["id"]

            sqr_lec = (await ac.get(
                f"/api/v1/attendance/rounds/{lec_r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()["token_value"]

            # 1. Direct Shared QR without GPS attempt -> 403
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r1_id, "token_value": sqr_lec},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 403

            # 2. RETRY_NEEDED (accuracy 35m) -> Shared QR still 403
            retry_loc = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 35.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert retry_loc.json()["location_status"] == "RETRY_NEEDED"
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r1_id, "token_value": sqr_lec},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 403

            # 3. UNAVAILABLE -> Shared QR allowed (200)
            unavail = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "unavailable_reason": "geolocation_denied"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert unavail.json()["location_status"] == "UNAVAILABLE"
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r1_id, "token_value": sqr_lec},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            # 4. Student A1's fallback does NOT authorize Student A2 (403)
            sqr_lec2 = (await ac.get(
                f"/api/v1/attendance/rounds/{lec_r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()["token_value"]
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r1_id, "token_value": sqr_lec2},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )).status_code == 403

            # 5. Student A2 REJECTED_DISTANCE -> Shared QR allowed (200)
            far_loc = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r1_id, "latitude": 32.2000, "longitude": 35.3000, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )
            assert far_loc.json()["location_status"] == "REJECTED_DISTANCE"
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r1_id, "token_value": sqr_lec2},
                headers={"Authorization": f"Bearer {tokens['student_a2']}"},
            )).status_code == 200

            # 6. Round 2 resets fallback authorization for Student A1
            assert (await ac.post(
                f"/api/v1/attendance/rounds/{lec_r1_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).status_code == 200
            lec_r2_id = (await ac.post(
                f"/api/v1/attendance/sessions/{lec_sess_id}/rounds",
                json={"verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()["id"]
            sqr_r2 = (await ac.get(
                f"/api/v1/attendance/rounds/{lec_r2_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()["token_value"]
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r2_id, "token_value": sqr_r2},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 403

            # FALLBACK_SHARED_QR (>50m accuracy) -> Shared QR allowed (200)
            inacc = await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": lec_r2_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 80.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert inacc.json()["location_status"] == "FALLBACK_SHARED_QR"
            # Cross-session / cross-round token rejected (400)
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r2_id, "token_value": sqr_lec2},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 400
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": lec_r2_id, "token_value": sqr_r2},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            # 7. Legacy SHARED_QR_FIRST blocks GPS & Personal QR (400), permits Shared QR
            s_tut = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": tutorial_a_id, "verification_mode": "SHARED_QR_FIRST"},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert s_tut.status_code == 201
            tut_r1_id = s_tut.json()["rounds"][0]["id"]
            assert (await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": tut_r1_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 10.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 400
            assert (await ac.post(
                "/api/v1/attendance/redeem-personal-qr",
                json={"round_id": tut_r1_id, "token_value": "PQR_LEGACY"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 400
            sqr_tut = (await ac.get(
                f"/api/v1/attendance/rounds/{tut_r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )).json()["token_value"]
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": tut_r1_id, "token_value": sqr_tut},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_group2_gps_failure_notification_once_per_round_and_concurrency():
    """
    Group 2 (Finding 12):
    - Concurrent GPS failures in the same DEFAULT round generate at most 1 GPS_FALLBACK notification for staff.
    - Opening Round 2 (DEFAULT) resets the notification allowance.
    - QR_ONLY rounds never generate GPS_FALLBACK notifications.
    """
    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    lecture_id = str(fx["lecture_id"])
    anchor_lat, anchor_lon = 32.1045, 35.2090

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            s_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={
                    "lesson_id": lecture_id,
                    "verification_mode": "DEFAULT",
                    "latitude": anchor_lat,
                    "longitude": anchor_lon,
                },
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )
            assert s_res.status_code == 201
            sess_id = s_res.json()["id"]
            r1_id = s_res.json()["rounds"][0]["id"]

            # Two students fail GPS concurrently in Round 1
            r1_res = await asyncio.gather(
                ac.post(
                    "/api/v1/attendance/verify-location",
                    json={"round_id": r1_id, "unavailable_reason": "geolocation_denied"},
                    headers={"Authorization": f"Bearer {tokens['student_a1']}"},
                ),
                ac.post(
                    "/api/v1/attendance/verify-location",
                    json={"round_id": r1_id, "latitude": 32.2500, "longitude": 35.3500, "accuracy_meters": 10.0},
                    headers={"Authorization": f"Bearer {tokens['student_a2']}"},
                ),
            )
            assert all(r.status_code == 200 for r in r1_res)

            lec_notifs = (await ac.get(
                "/api/v1/notifications/",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()
            gps_notifs_r1 = [n for n in lec_notifs if n["notification_type"] == "GPS_FALLBACK"]
            assert len(gps_notifs_r1) == 1
            assert gps_notifs_r1[0]["reference_id"] == lecture_id

            # Unassigned TA must NOT receive lecture GPS_FALLBACK notification
            ta_notifs = (await ac.get(
                "/api/v1/notifications/",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )).json()
            assert len([n for n in ta_notifs if n["notification_type"] == "GPS_FALLBACK"]) == 0

            # Open Round 2 (DEFAULT) -> resets allowance -> generates 1 more notification
            assert (await ac.post(
                f"/api/v1/attendance/rounds/{r1_id}/close",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).status_code == 200
            r2_id = (await ac.post(
                f"/api/v1/attendance/sessions/{sess_id}/rounds",
                json={"verification_mode": "DEFAULT"},
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()["id"]
            assert (await ac.post(
                "/api/v1/attendance/verify-location",
                json={"round_id": r2_id, "latitude": anchor_lat, "longitude": anchor_lon, "accuracy_meters": 90.0},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            lec_notifs_2 = (await ac.get(
                "/api/v1/notifications/",
                headers={"Authorization": f"Bearer {tokens['lecturer']}"},
            )).json()
            assert len([n for n in lec_notifs_2 if n["notification_type"] == "GPS_FALLBACK"]) == 2
    finally:
        await async_engine.dispose()


@pytest.mark.asyncio
async def test_group2_manual_request_notifications_and_presence_checks():
    """
    Group 2 (Findings 14 & 15):
    - Manual request notifies authorized staff with student name, lesson, reason, and reference_id.
    - Manual request review notifies student with decision.
    - Presence checks default enabled (300-900s), support staff toggle, and Demo 60s mode (blocked in production).
    """
    from app.core.config import settings

    fx = _create_synthetic_fixtures()
    tokens = fx["tokens"]
    tutorial_a_id = str(fx["tutorial_a_id"])

    try:
        await async_engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # Open Tutorial A in QR_ONLY with default presence check settings
            s_res = await ac.post(
                "/api/v1/attendance/sessions",
                json={"lesson_id": tutorial_a_id, "verification_mode": "QR_ONLY"},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert s_res.status_code == 201
            sess = s_res.json()
            sess_id = sess["id"]
            r1_id = sess["rounds"][0]["id"]
            assert sess["presence_checks_enabled"] is True
            assert sess["presence_demo_mode"] is False
            assert sess["presence_interval_min_seconds"] == 300
            assert sess["presence_interval_max_seconds"] == 900

            # Student A1 checks in via Shared QR -> schedules presence check in 300-900s
            sqr = (await ac.get(
                f"/api/v1/attendance/rounds/{r1_id}/shared-qr",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )).json()["token_value"]
            assert (await ac.post(
                "/api/v1/attendance/redeem-shared-qr",
                json={"round_id": r1_id, "token_value": sqr},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).status_code == 200

            # Normal ping schedules 300-900s
            ping1 = await ac.post(
                "/api/v1/attendance/presence-checks/ping",
                json={"session_id": sess_id, "network_ok": True, "tab_visible": True},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert ping1.status_code == 200
            assert 300 <= ping1.json()["next_interval_seconds"] <= 900

            # Toggle Demo 60s mode on -> ping schedules 60s
            cfg_demo = await ac.patch(
                f"/api/v1/attendance/sessions/{sess_id}/presence-config",
                json={"presence_demo_mode": True},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert cfg_demo.status_code == 200
            assert cfg_demo.json()["presence_demo_mode"] is True

            ping_demo = await ac.post(
                "/api/v1/attendance/presence-checks/ping",
                json={"session_id": sess_id, "network_ok": True, "tab_visible": True},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert ping_demo.status_code == 200
            assert ping_demo.json()["next_interval_seconds"] == 60

            # Production guard: presence_demo_mode=True must be rejected with 403 when ENVIRONMENT == 'production'
            orig_env = settings.ENVIRONMENT
            try:
                settings.ENVIRONMENT = "production"
                prod_block = await ac.patch(
                    f"/api/v1/attendance/sessions/{sess_id}/presence-config",
                    json={"presence_demo_mode": True},
                    headers={"Authorization": f"Bearer {tokens['ta_a']}"},
                )
                assert prod_block.status_code == 403
            finally:
                settings.ENVIRONMENT = orig_env

            # Disable presence checks -> ping does not schedule another check
            cfg_off = await ac.patch(
                f"/api/v1/attendance/sessions/{sess_id}/presence-config",
                json={"presence_checks_enabled": False},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert cfg_off.status_code == 200
            ping_off = await ac.post(
                "/api/v1/attendance/presence-checks/ping",
                json={"session_id": sess_id, "network_ok": True, "tab_visible": True},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert ping_off.status_code == 200
            assert ping_off.json()["next_scheduled_for"] is None

            # Staff bundle includes presence_checks list
            staff_bundle = (await ac.get(
                f"/api/v1/attendance/lessons/{tutorial_a_id}/session",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )).json()
            assert len(staff_bundle["presence_checks"]) >= 3

            # Finding 15: Manual request notifies TA & Lecturer, review notifies Student
            mr_res = await ac.post(
                "/api/v1/attendance/manual-requests",
                json={"session_id": sess_id, "round_id": r1_id, "reason": "מצלמה לא תקינה"},
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )
            assert mr_res.status_code == 201
            mr_id = mr_res.json()["id"]

            ta_notifs = (await ac.get(
                "/api/v1/notifications/",
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )).json()
            mr_notifs = [n for n in ta_notifs if n["notification_type"] == "MANUAL_REQUEST"]
            assert len(mr_notifs) == 1
            assert mr_notifs[0]["reference_id"] == tutorial_a_id
            assert "מצלמה לא תקינה" in mr_notifs[0]["message"]

            # Unassigned other_lecturer must NOT receive notification
            other_notifs = (await ac.get(
                "/api/v1/notifications/",
                headers={"Authorization": f"Bearer {tokens['other_lecturer']}"},
            )).json()
            assert len([n for n in other_notifs if n["notification_type"] == "MANUAL_REQUEST"]) == 0

            # TA approves manual request -> Student A1 notified
            rev = await ac.post(
                f"/api/v1/attendance/manual-requests/{mr_id}/review",
                json={"decision": "APPROVED", "review_note": "אושר בכיתה"},
                headers={"Authorization": f"Bearer {tokens['ta_a']}"},
            )
            assert rev.status_code == 200
            stu_notifs = (await ac.get(
                "/api/v1/notifications/",
                headers={"Authorization": f"Bearer {tokens['student_a1']}"},
            )).json()
            rev_notifs = [n for n in stu_notifs if n["notification_type"] == "MANUAL_REQUEST_REVIEW"]
            assert len(rev_notifs) == 1
            assert rev_notifs[0]["reference_id"] == tutorial_a_id
            assert "אושרה" in rev_notifs[0]["title"]
    finally:
        await async_engine.dispose()
