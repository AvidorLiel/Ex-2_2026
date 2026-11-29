from datetime import datetime, timedelta, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.academic import CourseEnrollment, Lesson
from app.models.attendance import (
    AttendanceManualRequest,
    AttendancePresenceCheck,
    AttendanceQRToken,
    AttendanceRecord,
    AttendanceRound,
    AttendanceRoundResult,
    AttendanceSession,
    AttendanceSessionStatus,
    AttendanceStatus,
    LocationCheckStatus,
    ManualRequestStatus,
    PresenceCheckStatus,
    QRTokenType,
    RoundResultStatus,
    VerificationMethod,
    VerificationMode,
)
from app.models.auth import User
from app.schemas.attendance import (
    AttendanceRecordOut,
    AttendanceRoundCreate,
    AttendanceRoundOut,
    AttendanceSessionCreate,
    AttendanceSessionOut,
    BatchManualRequestReview,
    LocationVerifyRequest,
    LocationVerifyResponse,
    ManualRequestCreate,
    ManualRequestOut,
    ManualRequestReview,
    PersonalQRRedeemRequest,
    PresenceCheckOut,
    PresenceCheckPingRequest,
    PresenceCheckResponse,
    PresenceConfigUpdate,
    RecordOverrideRequest,
    RoundVerificationResponse,
    SharedQRChallengeOut,
    SharedQRRedeemRequest,
    StudentAttendanceStatusOut,
)
from app.services.attendance_service import (
    evaluate_location,
    generate_secure_token,
    get_authorized_lesson_staff_user_ids,
    get_effective_tutorial_group_id,
    get_lesson_or_404,
    get_or_create_attendance_record,
    next_presence_check_delay_seconds,
    verify_staff_lesson_access,
    verify_student_lesson_access,
)
from app.services.polls_comments_service import create_notification

router = APIRouter(prefix="/attendance", tags=["Attendance"])


async def _get_session_with_lesson(
    db: AsyncSession, session_id: uuid.UUID
) -> tuple[AttendanceSession, Lesson]:
    res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == session_id)
        .options(selectinload(AttendanceSession.rounds))
    )
    session = res.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance session not found")
    lesson = await get_lesson_or_404(db, session.lesson_id)
    return session, lesson


async def _get_round_with_session_lesson(
    db: AsyncSession, round_id: uuid.UUID
) -> tuple[AttendanceRound, AttendanceSession, Lesson]:
    res = await db.execute(select(AttendanceRound).where(AttendanceRound.id == round_id))
    rnd = res.scalar_one_or_none()
    if not rnd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance round not found")
    session, lesson = await _get_session_with_lesson(db, rnd.session_id)
    return rnd, session, lesson


async def _schedule_next_presence_check(
    db: AsyncSession,
    session: AttendanceSession,
    record_id: uuid.UUID,
    student_id: uuid.UUID,
    now: datetime,
) -> tuple[Optional[datetime], Optional[int]]:
    if not session.presence_checks_enabled:
        return None, None
    demo_active = bool(session.presence_demo_mode and settings.ENVIRONMENT != "production")
    delay_sec = next_presence_check_delay_seconds(
        min_seconds=session.presence_interval_min_seconds,
        max_seconds=session.presence_interval_max_seconds,
        demo_mode=demo_active,
    )
    scheduled_for = now + timedelta(seconds=delay_sec)
    check = AttendancePresenceCheck(
        record_id=record_id,
        session_id=session.id,
        student_id=student_id,
        scheduled_for=scheduled_for,
        status=PresenceCheckStatus.PENDING,
        check_method="HEARTBEAT",
    )
    db.add(check)
    return scheduled_for, delay_sec


def _serialize_record(record: AttendanceRecord) -> AttendanceRecordOut:
    student = getattr(record, "student", None)
    return AttendanceRecordOut(
        id=record.id,
        session_id=record.session_id,
        student_id=record.student_id,
        student_name=student.full_name if student else None,
        student_email=student.email if student else None,
        university_id=student.university_id if student else None,
        status=record.status,
        entry_at=record.entry_at,
        exit_at=record.exit_at,
        last_verified_at=record.last_verified_at,
        is_provisional_duration=record.is_provisional_duration,
        manual_override_by=record.manual_override_by,
        manual_override_at=record.manual_override_at,
        manual_override_reason=record.manual_override_reason,
        audit_history=record.audit_history or [],
        round_results=record.round_results or [],
    )


def _serialize_manual_request(req: AttendanceManualRequest) -> ManualRequestOut:
    student = getattr(req, "student", None)
    return ManualRequestOut(
        id=req.id,
        record_id=req.record_id,
        session_id=req.session_id,
        student_id=req.student_id,
        student_name=student.full_name if student else None,
        student_email=student.email if student else None,
        round_id=req.round_id,
        reason=req.reason,
        status=req.status,
        submitted_at=req.submitted_at,
        reviewed_by=req.reviewed_by,
        reviewed_at=req.reviewed_at,
        review_note=req.review_note,
    )


# ---------------------------------------------------------------------------
# Staff Session & Round Management
# ---------------------------------------------------------------------------


@router.post("/sessions", response_model=AttendanceSessionOut, status_code=status.HTTP_201_CREATED)
async def open_attendance_session(
    req: AttendanceSessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    lesson = await get_lesson_or_404(db, req.lesson_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if not lesson.attendance_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attendance is disabled for this lesson",
        )

    existing = await db.execute(
        select(AttendanceSession).where(
            AttendanceSession.lesson_id == lesson.id,
            AttendanceSession.status == AttendanceSessionStatus.OPEN,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An open attendance session already exists for this lesson",
        )

    if req.presence_demo_mode and settings.ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accelerated demo presence check mode is disabled in production",
        )
    if req.presence_interval_min_seconds > req.presence_interval_max_seconds:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="presence_interval_min_seconds must not exceed presence_interval_max_seconds",
        )

    now = datetime.now(timezone.utc)
    if req.verification_mode == VerificationMode.QR_ONLY:
        session_lat = None
        session_lon = None
    else:
        session_lat = req.latitude if req.latitude is not None else lesson.latitude
        session_lon = req.longitude if req.longitude is not None else lesson.longitude

    session = AttendanceSession(
        lesson_id=lesson.id,
        opened_by=current_user.id,
        status=AttendanceSessionStatus.OPEN,
        verification_mode=req.verification_mode,
        latitude=session_lat,
        longitude=session_lon,
        allowed_radius_meters=req.allowed_radius_meters or lesson.allowed_radius_meters,
        accuracy_auto_approve_meters=req.accuracy_auto_approve_meters,
        accuracy_retry_max_meters=req.accuracy_retry_max_meters,
        shared_qr_interval_ms=req.shared_qr_interval_ms,
        presence_checks_enabled=req.presence_checks_enabled,
        presence_demo_mode=req.presence_demo_mode,
        presence_interval_min_seconds=req.presence_interval_min_seconds,
        presence_interval_max_seconds=req.presence_interval_max_seconds,
        opened_at=now,
    )
    db.add(session)
    await db.flush()

    # Automatically open Round 1
    round1 = AttendanceRound(
        session_id=session.id,
        round_number=1,
        is_active=True,
        verification_mode=req.verification_mode,
        opened_by=current_user.id,
        opened_at=now,
    )
    db.add(round1)

    # Pre-create central AttendanceRecord for enrolled students in the course
    enr_res = await db.execute(
        select(CourseEnrollment).where(
            CourseEnrollment.course_id == lesson.course_id,
            CourseEnrollment.is_active == True,
        )
    )
    for enr in enr_res.scalars().all():
        if lesson.tutorial_group_id:
            effective_group_id = await get_effective_tutorial_group_id(
                db,
                student_id=enr.user_id,
                course_id=lesson.course_id,
                lesson_time=lesson.scheduled_start_time,
                fallback_group_id=enr.current_tutorial_group_id,
            )
            if effective_group_id != lesson.tutorial_group_id:
                continue
        db.add(
            AttendanceRecord(
                session_id=session.id,
                student_id=enr.user_id,
                status=AttendanceStatus.ABSENT,
                audit_history=[],
            )
        )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An open attendance session already exists for this lesson",
        )
    res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == session.id)
        .options(selectinload(AttendanceSession.rounds))
    )
    return res.scalar_one()


@router.get("/lessons/{lesson_id}/session")
async def get_lesson_attendance_session_staff(
    lesson_id: uuid.UUID,
    session_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    lesson = await get_lesson_or_404(db, lesson_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.lesson_id == lesson.id)
        .options(selectinload(AttendanceSession.rounds))
        .order_by(AttendanceSession.opened_at.desc())
    )
    all_sessions = res.scalars().all()
    if not all_sessions:
        return {"session": None, "records": [], "manual_requests": [], "sessions_history": []}

    if session_id is not None:
        session = next((s for s in all_sessions if s.id == session_id), None)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance session not found for this lesson")
    else:
        session = next((s for s in all_sessions if s.status == AttendanceSessionStatus.OPEN), all_sessions[0])

    rec_res = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.session_id == session.id)
        .options(
            selectinload(AttendanceRecord.student),
            selectinload(AttendanceRecord.round_results),
        )
    )
    records = [_serialize_record(r) for r in rec_res.scalars().all()]

    req_res = await db.execute(
        select(AttendanceManualRequest)
        .where(AttendanceManualRequest.session_id == session.id)
        .options(selectinload(AttendanceManualRequest.student))
        .order_by(AttendanceManualRequest.submitted_at.desc())
    )
    manual_requests = [_serialize_manual_request(m) for m in req_res.scalars().all()]

    pc_res = await db.execute(
        select(AttendancePresenceCheck)
        .where(AttendancePresenceCheck.session_id == session.id)
        .options(selectinload(AttendancePresenceCheck.student))
        .order_by(AttendancePresenceCheck.scheduled_for.desc())
    )
    presence_checks = [
        {
            "id": str(pc.id),
            "record_id": str(pc.record_id),
            "session_id": str(pc.session_id),
            "student_id": str(pc.student_id),
            "student_name": pc.student.full_name if pc.student else None,
            "student_email": pc.student.email if pc.student else None,
            "scheduled_for": pc.scheduled_for.isoformat(),
            "checked_at": pc.checked_at.isoformat() if pc.checked_at else None,
            "status": pc.status.value,
            "check_method": pc.check_method,
            "failure_reason": pc.failure_reason,
        }
        for pc in pc_res.scalars().all()
    ]

    return {
        "session": AttendanceSessionOut.model_validate(session),
        "records": records,
        "manual_requests": manual_requests,
        "presence_checks": presence_checks,
        "sessions_history": [AttendanceSessionOut.model_validate(s) for s in all_sessions],
    }


@router.patch("/sessions/{session_id}/presence-config", response_model=AttendanceSessionOut)
async def update_presence_config(
    session_id: uuid.UUID,
    req: PresenceConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session, lesson = await _get_session_with_lesson(db, session_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if session.status != AttendanceSessionStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot update presence configuration on a closed session",
        )

    if req.presence_demo_mode is True and settings.ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accelerated demo presence check mode is disabled in production",
        )

    new_min = (
        req.presence_interval_min_seconds
        if req.presence_interval_min_seconds is not None
        else session.presence_interval_min_seconds
    )
    new_max = (
        req.presence_interval_max_seconds
        if req.presence_interval_max_seconds is not None
        else session.presence_interval_max_seconds
    )
    if new_min > new_max:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="presence_interval_min_seconds must not exceed presence_interval_max_seconds",
        )

    if req.presence_checks_enabled is not None:
        session.presence_checks_enabled = req.presence_checks_enabled
    if req.presence_demo_mode is not None:
        session.presence_demo_mode = req.presence_demo_mode
    session.presence_interval_min_seconds = new_min
    session.presence_interval_max_seconds = new_max

    await db.commit()
    res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == session.id)
        .options(selectinload(AttendanceSession.rounds))
    )
    return res.scalar_one()


@router.post("/sessions/{session_id}/close", response_model=AttendanceSessionOut)
async def close_attendance_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session, lesson = await _get_session_with_lesson(db, session_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if session.status == AttendanceSessionStatus.CLOSED:
        return session

    now = datetime.now(timezone.utc)
    session.status = AttendanceSessionStatus.CLOSED
    session.closed_at = now
    session.closed_by = current_user.id

    # Close any active round
    for rnd in session.rounds:
        if rnd.is_active:
            rnd.is_active = False
            rnd.closed_at = now
            rnd.closed_by = current_user.id

    # Estimate exit for present students without registered exit_at (provisional duration)
    rec_res = await db.execute(
        select(AttendanceRecord).where(AttendanceRecord.session_id == session.id)
    )
    for rec in rec_res.scalars().all():
        if rec.entry_at is not None and rec.exit_at is None:
            rec.exit_at = rec.last_verified_at or rec.entry_at
            rec.is_provisional_duration = True

    # Finalize any pending presence checks as INCONCLUSIVE (never ABSENT)
    pc_res = await db.execute(
        select(AttendancePresenceCheck).where(
            AttendancePresenceCheck.session_id == session.id,
            AttendancePresenceCheck.status == PresenceCheckStatus.PENDING,
        )
    )
    for pc in pc_res.scalars().all():
        pc.status = PresenceCheckStatus.INCONCLUSIVE
        pc.failure_reason = "session_closed_before_check"
        pc.checked_at = now

    await db.commit()
    res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.id == session.id)
        .options(selectinload(AttendanceSession.rounds))
    )
    return res.scalar_one()


@router.post("/sessions/{session_id}/rounds", response_model=AttendanceRoundOut, status_code=status.HTTP_201_CREATED)
async def open_new_round(
    session_id: uuid.UUID,
    req: AttendanceRoundCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session, lesson = await _get_session_with_lesson(db, session_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if session.status != AttendanceSessionStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot open a round on a closed attendance session",
        )

    active_round = next((r for r in session.rounds if r.is_active), None)
    if active_round:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Round {active_round.round_number} is still active. Close it before opening a new round.",
        )

    next_num = max((r.round_number for r in session.rounds), default=0) + 1
    now = datetime.now(timezone.utc)
    new_round = AttendanceRound(
        session_id=session.id,
        round_number=next_num,
        is_active=True,
        verification_mode=req.verification_mode or session.verification_mode,
        opened_by=current_user.id,
        opened_at=now,
    )
    db.add(new_round)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only one active round is allowed per session",
        )
    await db.refresh(new_round)
    return new_round


@router.post("/rounds/{round_id}/close", response_model=AttendanceRoundOut)
async def close_round(
    round_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rnd, session, lesson = await _get_round_with_session_lesson(db, round_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if rnd.is_active:
        rnd.is_active = False
        rnd.closed_at = datetime.now(timezone.utc)
        rnd.closed_by = current_user.id
        await db.commit()
        await db.refresh(rnd)
    return rnd


@router.get("/rounds/{round_id}/shared-qr", response_model=SharedQRChallengeOut)
async def get_shared_qr_challenge(
    round_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rnd, session, lesson = await _get_round_with_session_lesson(db, round_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if session.status != AttendanceSessionStatus.OPEN or not rnd.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Shared QR can only be generated for an active round in an open session",
        )

    now = datetime.now(timezone.utc)
    # Allow ~2.5s window for network/camera latency while rotating display every 500ms
    validity_ms = max(session.shared_qr_interval_ms * 4, 2000)
    expires_at = now + timedelta(milliseconds=validity_ms)
    token_val = generate_secure_token("SQR")

    qr_token = AttendanceQRToken(
        round_id=rnd.id,
        student_id=None,
        token_type=QRTokenType.SHARED_CHALLENGE,
        token_value=token_val,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(qr_token)
    await db.commit()

    return SharedQRChallengeOut(
        round_id=rnd.id,
        token_value=token_val,
        expires_at=expires_at,
        rotation_interval_ms=session.shared_qr_interval_ms,
    )


# ---------------------------------------------------------------------------
# Student Attendance Flow
# ---------------------------------------------------------------------------


@router.get("/lessons/{lesson_id}/my-status", response_model=StudentAttendanceStatusOut)
async def get_my_attendance_status(
    lesson_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    lesson = await get_lesson_or_404(db, lesson_id)
    await verify_student_lesson_access(db, current_user, lesson)

    sess_res = await db.execute(
        select(AttendanceSession)
        .where(AttendanceSession.lesson_id == lesson.id)
        .options(selectinload(AttendanceSession.rounds))
        .order_by(AttendanceSession.opened_at.desc())
    )
    all_sessions = sess_res.scalars().all()
    if not all_sessions:
        return StudentAttendanceStatusOut(lesson_id=lesson.id)
    session = next((s for s in all_sessions if s.status == AttendanceSessionStatus.OPEN), all_sessions[0])

    active_round = next((r for r in session.rounds if r.is_active), None)

    rec_res = await db.execute(
        select(AttendanceRecord)
        .where(
            AttendanceRecord.session_id == session.id,
            AttendanceRecord.student_id == current_user.id,
        )
        .options(selectinload(AttendanceRecord.round_results))
    )
    record = rec_res.scalar_one_or_none()

    current_round_result = None
    if active_round and record:
        current_round_result = next(
            (rr for rr in record.round_results if rr.round_id == active_round.id), None
        )

    req_res = await db.execute(
        select(AttendanceManualRequest)
        .where(
            AttendanceManualRequest.session_id == session.id,
            AttendanceManualRequest.student_id == current_user.id,
        )
        .order_by(AttendanceManualRequest.submitted_at.desc())
    )
    manual_requests = [_serialize_manual_request(m) for m in req_res.scalars().all()]

    pc_res = await db.execute(
        select(AttendancePresenceCheck)
        .where(
            AttendancePresenceCheck.session_id == session.id,
            AttendancePresenceCheck.student_id == current_user.id,
        )
        .order_by(AttendancePresenceCheck.scheduled_for.desc())
    )
    presence_checks = [PresenceCheckOut.model_validate(pc) for pc in pc_res.scalars().all()]

    return StudentAttendanceStatusOut(
        lesson_id=lesson.id,
        session=AttendanceSessionOut.model_validate(session),
        active_round=AttendanceRoundOut.model_validate(active_round) if active_round else None,
        record=_serialize_record(record) if record else None,
        current_round_result=current_round_result,
        manual_requests=manual_requests,
        presence_checks=presence_checks,
    )


@router.post("/verify-location", response_model=LocationVerifyResponse)
async def verify_student_location(
    req: LocationVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rnd, session, lesson = await _get_round_with_session_lesson(db, req.round_id)
    await verify_student_lesson_access(db, current_user, lesson)

    if session.status != AttendanceSessionStatus.OPEN or not rnd.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attendance round is not active",
        )

    if rnd.verification_mode == VerificationMode.QR_ONLY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Location verification is disabled in QR-only mode",
        )
    if rnd.verification_mode == VerificationMode.SHARED_QR_FIRST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Location verification is disabled in Shared QR First mode",
        )

    record = await get_or_create_attendance_record(db, session.id, current_user.id)

    rr_res = await db.execute(
        select(AttendanceRoundResult).where(
            AttendanceRoundResult.round_id == rnd.id,
            AttendanceRoundResult.student_id == current_user.id,
        )
    )
    round_result = rr_res.scalar_one_or_none()
    if round_result and round_result.status == RoundResultStatus.PRESENT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attendance already verified for this round",
        )

    loc_status, distance, msg_he, next_step = evaluate_location(
        session_lat=session.latitude,
        session_lon=session.longitude,
        allowed_radius_meters=session.allowed_radius_meters,
        accuracy_auto_approve_meters=session.accuracy_auto_approve_meters,
        accuracy_retry_max_meters=session.accuracy_retry_max_meters,
        student_lat=req.latitude,
        student_lon=req.longitude,
        accuracy_meters=req.accuracy_meters,
        unavailable_reason=req.unavailable_reason,
    )

    if not round_result:
        round_result = AttendanceRoundResult(
            round_id=rnd.id,
            record_id=record.id,
            student_id=current_user.id,
            status=RoundResultStatus.PENDING,
        )
        db.add(round_result)

    round_result.location_status = loc_status
    round_result.latitude = req.latitude
    round_result.longitude = req.longitude
    round_result.accuracy_meters = req.accuracy_meters
    round_result.distance_meters = distance

    personal_qr_token = None
    personal_qr_expires_at = None

    if loc_status == LocationCheckStatus.APPROVED:
        now = datetime.now(timezone.utc)
        # Reuse active unused personal QR token if one exists for this student+round, else issue new
        tok_res = await db.execute(
            select(AttendanceQRToken).where(
                AttendanceQRToken.round_id == rnd.id,
                AttendanceQRToken.student_id == current_user.id,
                AttendanceQRToken.token_type == QRTokenType.PERSONAL,
                AttendanceQRToken.is_used == False,
                AttendanceQRToken.expires_at > now,
            )
        )
        existing_tok = tok_res.scalar_one_or_none()
        if existing_tok:
            personal_qr_token = existing_tok.token_value
            personal_qr_expires_at = existing_tok.expires_at
        else:
            personal_qr_expires_at = now + timedelta(minutes=5)
            personal_qr_token = generate_secure_token("PQR")
            db.add(
                AttendanceQRToken(
                    round_id=rnd.id,
                    student_id=current_user.id,
                    token_type=QRTokenType.PERSONAL,
                    token_value=personal_qr_token,
                    expires_at=personal_qr_expires_at,
                    is_used=False,
                )
            )

    # Finding 12: Notify authorized staff at most once per GPS round on first failure/fallback
    if rnd.verification_mode == VerificationMode.DEFAULT and loc_status in (
        LocationCheckStatus.FALLBACK_SHARED_QR,
        LocationCheckStatus.REJECTED_DISTANCE,
        LocationCheckStatus.UNAVAILABLE,
    ):
        await db.flush()
        notify_res = await db.execute(
            update(AttendanceRound)
            .where(
                AttendanceRound.id == rnd.id,
                AttendanceRound.gps_failure_notified == False,
            )
            .values(gps_failure_notified=True)
            .returning(AttendanceRound.id)
        )
        if notify_res.scalar_one_or_none() is not None:
            staff_ids = await get_authorized_lesson_staff_user_ids(db, lesson)
            for staff_uid in staff_ids:
                if staff_uid != current_user.id:
                    await create_notification(
                        db,
                        user_id=staff_uid,
                        title="כשל GPS ומעבר לגיבוי QR",
                        message=f"בשיעור {lesson.title} (סבב {rnd.round_number}) סטודנט עבר למסלול גיבוי QR משותף עקב כשל אימות מיקום.",
                        notification_type="GPS_FALLBACK",
                        reference_id=lesson.id,
                    )

    await db.commit()

    return LocationVerifyResponse(
        location_status=loc_status,
        distance_meters=distance,
        accuracy_meters=req.accuracy_meters,
        allowed_radius_meters=session.allowed_radius_meters,
        message_he=msg_he,
        next_step=next_step,
        personal_qr_token=personal_qr_token,
        personal_qr_expires_at=personal_qr_expires_at,
    )


@router.post("/redeem-personal-qr", response_model=RoundVerificationResponse)
async def redeem_personal_qr(
    req: PersonalQRRedeemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rnd, session, lesson = await _get_round_with_session_lesson(db, req.round_id)
    await verify_student_lesson_access(db, current_user, lesson)

    if session.status != AttendanceSessionStatus.OPEN or not rnd.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Attendance round is not active")

    now = datetime.now(timezone.utc)
    tok_res = await db.execute(
        select(AttendanceQRToken)
        .where(
            AttendanceQRToken.round_id == rnd.id,
            AttendanceQRToken.student_id == current_user.id,
            AttendanceQRToken.token_type == QRTokenType.PERSONAL,
            AttendanceQRToken.token_value == req.token_value,
        )
        .with_for_update()
    )
    token = tok_res.scalar_one_or_none()
    if not token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid personal QR token")
    if token.is_used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Personal QR token has already been used",
        )
    if token.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Personal QR token has expired",
        )

    record = await get_or_create_attendance_record(db, session.id, current_user.id)
    rr_res = await db.execute(
        select(AttendanceRoundResult)
        .where(
            AttendanceRoundResult.round_id == rnd.id,
            AttendanceRoundResult.student_id == current_user.id,
        )
        .with_for_update()
    )
    round_result = rr_res.scalar_one_or_none()
    if round_result and round_result.status == RoundResultStatus.PRESENT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attendance already verified for this round",
        )

    if rnd.verification_mode in (VerificationMode.QR_ONLY, VerificationMode.SHARED_QR_FIRST):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Personal QR is not available in this verification mode",
        )

    if rnd.verification_mode == VerificationMode.DEFAULT:
        if not round_result or round_result.location_status != LocationCheckStatus.APPROVED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Location verification must be approved before redeeming personal QR",
            )

    token.is_used = True
    token.used_at = now

    if not round_result:
        round_result = AttendanceRoundResult(
            round_id=rnd.id,
            record_id=record.id,
            student_id=current_user.id,
        )
        db.add(round_result)

    round_result.status = RoundResultStatus.PRESENT
    round_result.method_used = VerificationMethod.LOCATION_AND_PERSONAL_QR
    round_result.verified_at = now

    record.status = AttendanceStatus.PRESENT
    if record.entry_at is None:
        record.entry_at = now
    record.last_verified_at = now

    next_check_at, _ = await _schedule_next_presence_check(db, session, record.id, current_user.id, now)
    await db.commit()

    return RoundVerificationResponse(
        round_id=rnd.id,
        record_id=record.id,
        round_status=round_result.status,
        record_status=record.status,
        method_used=VerificationMethod.LOCATION_AND_PERSONAL_QR,
        verified_at=now,
        next_presence_check_at=next_check_at,
        message_he="הנוכחות אומתה בהצלחה באמצעות מיקום ו-QR אישי!",
    )


@router.post("/redeem-shared-qr", response_model=RoundVerificationResponse)
async def redeem_shared_qr(
    req: SharedQRRedeemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rnd, session, lesson = await _get_round_with_session_lesson(db, req.round_id)
    await verify_student_lesson_access(db, current_user, lesson)

    if session.status != AttendanceSessionStatus.OPEN or not rnd.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Attendance round is not active")

    record = await get_or_create_attendance_record(db, session.id, current_user.id)
    rr_res = await db.execute(
        select(AttendanceRoundResult)
        .where(
            AttendanceRoundResult.round_id == rnd.id,
            AttendanceRoundResult.student_id == current_user.id,
        )
        .with_for_update()
    )
    round_result = rr_res.scalar_one_or_none()
    if round_result and round_result.status == RoundResultStatus.PRESENT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student has already redeemed attendance for this round",
        )

    # In DEFAULT (GPS + QR) mode, Shared QR is an authorized fallback only after a GPS attempt
    # reached FALLBACK_SHARED_QR, REJECTED_DISTANCE, or UNAVAILABLE for THIS student and THIS round.
    if rnd.verification_mode == VerificationMode.DEFAULT:
        authorized_fallback_statuses = (
            LocationCheckStatus.FALLBACK_SHARED_QR,
            LocationCheckStatus.REJECTED_DISTANCE,
            LocationCheckStatus.UNAVAILABLE,
        )
        if not round_result or round_result.location_status not in authorized_fallback_statuses:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shared QR in GPS+QR mode requires an authorized GPS fallback for this round",
            )

    now = datetime.now(timezone.utc)
    tok_res = await db.execute(
        select(AttendanceQRToken).where(
            AttendanceQRToken.round_id == rnd.id,
            AttendanceQRToken.token_type == QRTokenType.SHARED_CHALLENGE,
            AttendanceQRToken.token_value == req.token_value,
        )
    )
    token = tok_res.scalar_one_or_none()
    if not token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid shared QR challenge")
    if token.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Shared QR challenge has expired and cannot be replayed",
        )

    if not round_result:
        round_result = AttendanceRoundResult(
            round_id=rnd.id,
            record_id=record.id,
            student_id=current_user.id,
        )
        db.add(round_result)

    round_result.status = RoundResultStatus.PRESENT
    round_result.method_used = VerificationMethod.SHARED_QR
    round_result.verified_at = now

    record.status = AttendanceStatus.PRESENT
    if record.entry_at is None:
        record.entry_at = now
    record.last_verified_at = now

    next_check_at, _ = await _schedule_next_presence_check(db, session, record.id, current_user.id, now)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student has already redeemed attendance for this round",
        )

    return RoundVerificationResponse(
        round_id=rnd.id,
        record_id=record.id,
        round_status=round_result.status,
        record_status=record.status,
        method_used=VerificationMethod.SHARED_QR,
        verified_at=now,
        next_presence_check_at=next_check_at,
        message_he="הנוכחות אומתה בהצלחה באמצעות סריקת QR משותף!",
    )


# ---------------------------------------------------------------------------
# Periodic Presence Checks (7-13 min)
# ---------------------------------------------------------------------------


@router.post("/presence-checks/ping", response_model=PresenceCheckResponse)
async def ping_presence_check(
    req: PresenceCheckPingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session, lesson = await _get_session_with_lesson(db, req.session_id)
    await verify_student_lesson_access(db, current_user, lesson)

    rec_res = await db.execute(
        select(AttendanceRecord).where(
            AttendanceRecord.session_id == session.id,
            AttendanceRecord.student_id == current_user.id,
        )
    )
    record = rec_res.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found")

    now = datetime.now(timezone.utc)
    # Find latest PENDING presence check or create one
    pc_res = await db.execute(
        select(AttendancePresenceCheck)
        .where(
            AttendancePresenceCheck.record_id == record.id,
            AttendancePresenceCheck.status == PresenceCheckStatus.PENDING,
        )
        .order_by(AttendancePresenceCheck.scheduled_for.desc())
    )
    check = pc_res.scalars().first()
    if not check:
        check = AttendancePresenceCheck(
            record_id=record.id,
            session_id=session.id,
            student_id=current_user.id,
            scheduled_for=now,
            check_method="HEARTBEAT",
        )
        db.add(check)

    check.checked_at = now
    if req.network_ok and req.tab_visible:
        check.status = PresenceCheckStatus.SUCCESS
        check.failure_reason = None
        record.last_verified_at = now
        msg_he = "בדיקת נוכחות תקופתית ברקע הצליחה."
    else:
        # Master Prompt: Network/background failures are INCONCLUSIVE, never automatic ABSENT
        check.status = PresenceCheckStatus.INCONCLUSIVE
        check.failure_reason = req.failure_reason or (
            "network_unavailable" if not req.network_ok else "tab_backgrounded"
        )
        msg_he = "בדיקת הנוכחות סומנה כלא-חד-משמעית (Inconclusive) עקב מגבלת רשת/רקע — אינה נחשבת להיעדרות."

    next_scheduled = None
    next_interval = None
    if session.status == AttendanceSessionStatus.OPEN and session.presence_checks_enabled:
        next_scheduled, next_interval = await _schedule_next_presence_check(
            db, session, record.id, current_user.id, now
        )

    await db.commit()
    await db.refresh(check)
    return PresenceCheckResponse(
        check=PresenceCheckOut.model_validate(check),
        next_scheduled_for=next_scheduled,
        next_interval_seconds=next_interval,
        message_he=msg_he,
    )


# ---------------------------------------------------------------------------
# Manual Requests & Post-Closure Overrides
# ---------------------------------------------------------------------------


@router.post("/manual-requests", response_model=ManualRequestOut, status_code=status.HTTP_201_CREATED)
async def submit_manual_request(
    req: ManualRequestCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session, lesson = await _get_session_with_lesson(db, req.session_id)
    await verify_student_lesson_access(db, current_user, lesson)

    # Master Prompt: No new manual requests after closure
    if session.status != AttendanceSessionStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot submit new manual attendance requests after session closure",
        )

    if req.round_id is not None:
        rnd_res = await db.execute(
            select(AttendanceRound).where(
                AttendanceRound.id == req.round_id,
                AttendanceRound.session_id == session.id,
            )
        )
        if not rnd_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specified round_id does not belong to this attendance session",
            )

    record = await get_or_create_attendance_record(db, session.id, current_user.id)
    now = datetime.now(timezone.utc)
    manual_req = AttendanceManualRequest(
        record_id=record.id,
        session_id=session.id,
        student_id=current_user.id,
        round_id=req.round_id,
        reason=req.reason,
        status=ManualRequestStatus.PENDING,
        submitted_at=now,
    )
    db.add(manual_req)
    await db.flush()

    # Finding 15: Notify authorized staff about new manual attendance request
    staff_ids = await get_authorized_lesson_staff_user_ids(db, lesson)
    for staff_uid in staff_ids:
        if staff_uid != current_user.id:
            await create_notification(
                db,
                user_id=staff_uid,
                title="בקשת אימות נוכחות ידנית",
                message=f"{current_user.full_name} הגיש/ה בקשת אימות ידני בשיעור {lesson.title}: {req.reason}",
                notification_type="MANUAL_REQUEST",
                reference_id=lesson.id,
            )

    await db.commit()

    res = await db.execute(
        select(AttendanceManualRequest)
        .where(AttendanceManualRequest.id == manual_req.id)
        .options(selectinload(AttendanceManualRequest.student))
    )
    return _serialize_manual_request(res.scalar_one())


async def _apply_manual_review(
    db: AsyncSession,
    manual_req: AttendanceManualRequest,
    lesson: Lesson,
    decision: str,
    review_note: Optional[str],
    reviewer_id: uuid.UUID,
    now: datetime,
) -> None:
    manual_req.status = (
        ManualRequestStatus.APPROVED if decision == "APPROVED" else ManualRequestStatus.REJECTED
    )
    manual_req.reviewed_by = reviewer_id
    manual_req.reviewed_at = now
    manual_req.review_note = review_note

    if decision == "APPROVED":
        rec_res = await db.execute(
            select(AttendanceRecord).where(AttendanceRecord.id == manual_req.record_id)
        )
        record = rec_res.scalar_one()
        prev_status = record.status.value
        record.status = AttendanceStatus.PRESENT
        if record.entry_at is None:
            record.entry_at = manual_req.submitted_at
        record.last_verified_at = now
        history = list(record.audit_history or [])
        history.append(
            {
                "action": "MANUAL_REQUEST_APPROVED",
                "changed_by": str(reviewer_id),
                "changed_at": now.isoformat(),
                "previous_status": prev_status,
                "new_status": AttendanceStatus.PRESENT.value,
                "reason": review_note or manual_req.reason,
            }
        )
        record.audit_history = history

        if manual_req.round_id:
            rr_res = await db.execute(
                select(AttendanceRoundResult).where(
                    AttendanceRoundResult.round_id == manual_req.round_id,
                    AttendanceRoundResult.student_id == manual_req.student_id,
                )
            )
            rr = rr_res.scalar_one_or_none()
            if not rr:
                rr = AttendanceRoundResult(
                    round_id=manual_req.round_id,
                    record_id=record.id,
                    student_id=manual_req.student_id,
                )
                db.add(rr)
            rr.status = RoundResultStatus.PRESENT
            rr.method_used = VerificationMethod.MANUAL
            rr.verified_at = now

    decision_he = "אושרה" if decision == "APPROVED" else "נדחתה"
    note_suffix = f" ({review_note})" if review_note else ""
    await create_notification(
        db,
        user_id=manual_req.student_id,
        title=f"בקשת הנוכחות שלך {decision_he}",
        message=f"בקשת האימות הידני שלך בשיעור {lesson.title} {decision_he}{note_suffix}.",
        notification_type="MANUAL_REQUEST_REVIEW",
        reference_id=lesson.id,
    )


@router.post("/manual-requests/{request_id}/review", response_model=ManualRequestOut)
async def review_manual_request(
    request_id: uuid.UUID,
    req: ManualRequestReview,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AttendanceManualRequest)
        .where(AttendanceManualRequest.id == request_id)
        .options(selectinload(AttendanceManualRequest.student))
        .with_for_update()
    )
    manual_req = res.scalar_one_or_none()
    if not manual_req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Manual request not found")

    _, lesson = await _get_session_with_lesson(db, manual_req.session_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if manual_req.status != ManualRequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Manual request has already been processed ({manual_req.status.value})",
        )

    # Note: Requests submitted before closure remain available after closure!
    now = datetime.now(timezone.utc)
    await _apply_manual_review(db, manual_req, lesson, req.decision, req.review_note, current_user.id, now)
    await db.commit()
    await db.refresh(manual_req)
    return _serialize_manual_request(manual_req)


@router.post("/manual-requests/batch-review", response_model=List[ManualRequestOut])
async def batch_review_manual_requests(
    req: BatchManualRequestReview,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AttendanceManualRequest)
        .where(AttendanceManualRequest.id.in_(req.request_ids))
        .options(selectinload(AttendanceManualRequest.student))
        .with_for_update()
    )
    requests = res.scalars().all()
    if not requests:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No matching manual requests found")

    # Verify staff access for every distinct session represented in the batch
    session_lessons: dict[uuid.UUID, Lesson] = {}
    for m in requests:
        if m.session_id not in session_lessons:
            _, lesson = await _get_session_with_lesson(db, m.session_id)
            await verify_staff_lesson_access(db, current_user, lesson)
            session_lessons[m.session_id] = lesson

    already_processed = [m for m in requests if m.status != ManualRequestStatus.PENDING]
    if already_processed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="One or more manual requests in the batch have already been processed",
        )

    now = datetime.now(timezone.utc)
    for m in requests:
        await _apply_manual_review(
            db, m, session_lessons[m.session_id], req.decision, req.review_note, current_user.id, now
        )

    await db.commit()
    return [_serialize_manual_request(m) for m in requests]


@router.post("/records/{record_id}/override", response_model=AttendanceRecordOut)
async def override_attendance_record(
    record_id: uuid.UUID,
    req: RecordOverrideRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Post-closure or in-session manual correction with full audit history."""
    res = await db.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.id == record_id)
        .options(
            selectinload(AttendanceRecord.student),
            selectinload(AttendanceRecord.round_results),
        )
    )
    record = res.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found")

    _, lesson = await _get_session_with_lesson(db, record.session_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    now = datetime.now(timezone.utc)
    prev_status = record.status.value
    record.status = req.status
    record.manual_override_by = current_user.id
    record.manual_override_at = now
    record.manual_override_reason = req.reason

    if req.status in [AttendanceStatus.PRESENT, AttendanceStatus.LATE] and record.entry_at is None:
        record.entry_at = now
        record.last_verified_at = now

    history = list(record.audit_history or [])
    history.append(
        {
            "action": "STAFF_OVERRIDE",
            "changed_by": str(current_user.id),
            "changed_at": now.isoformat(),
            "previous_status": prev_status,
            "new_status": req.status.value,
            "reason": req.reason,
        }
    )
    record.audit_history = history

    await db.commit()
    await db.refresh(record)
    return _serialize_record(record)
