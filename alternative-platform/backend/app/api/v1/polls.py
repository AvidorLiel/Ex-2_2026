"""
Polls API: /api/v1/polls
"""
from datetime import datetime, timezone
from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.auth import User
from app.models.polls_comments import (
    Poll,
    PollAnswer,
    PollOption,
    PollParticipant,
    PollResponse,
    PollStatus,
    PollType,
    PollVisibility,
)
from app.schemas.polls_comments import (
    PollCreate,
    PollOut,
    PollResponseOut,
    PollSubmitRequest,
)
from app.services.polls_comments_service import (
    can_student_view_poll,
    can_view_results,
    check_auto_close,
    compute_poll_results,
    get_lesson_or_404,
    get_present_students_snapshot,
    verify_staff_lesson_access,
    verify_student_lesson_access,
)
from app.api.deps import get_current_user
from app.api.v1.ws import ws_manager

router = APIRouter(prefix="/polls", tags=["polls"])


async def _build_poll_out(db: AsyncSession, poll: Poll, current_user: User) -> PollOut:
    """Build a PollOut, attaching counts and results based on role."""
    participant_count = len(poll.participants)
    response_count = len(poll.responses)

    results = None
    text_responses = None
    rating_average = None

    if can_view_results(current_user, poll):
        results, text_responses, rating_average = await compute_poll_results(db, poll)

    return PollOut(
        id=poll.id,
        lesson_id=poll.lesson_id,
        course_id=poll.course_id,
        tutorial_group_id=poll.tutorial_group_id,
        created_by=poll.created_by,
        question=poll.question,
        poll_type=poll.poll_type,
        visibility=poll.visibility,
        status=poll.status,
        rating_min=poll.rating_min,
        rating_max=poll.rating_max,
        opened_at=poll.opened_at,
        closed_at=poll.closed_at,
        auto_closed=poll.auto_closed,
        options=poll.options,
        participant_count=participant_count,
        response_count=response_count,
        results=results,
        text_responses=text_responses,
        rating_average=rating_average,
    )


async def _load_poll_or_404(db: AsyncSession, poll_id: uuid.UUID) -> Poll:
    res = await db.execute(
        select(Poll)
        .where(Poll.id == poll_id)
        .options(
            selectinload(Poll.options),
            selectinload(Poll.participants),
            selectinload(Poll.responses),
        )
    )
    poll = res.scalar_one_or_none()
    if not poll:
        raise HTTPException(status_code=404, detail="Poll not found")
    return poll


@router.get("/lessons/{lesson_id}", response_model=List[PollOut])
async def list_polls(
    lesson_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lesson = await get_lesson_or_404(db, lesson_id)
    active_role = getattr(current_user, "_active_role", "student")

    if active_role == "student":
        await verify_student_lesson_access(db, current_user, lesson)
    else:
        await verify_staff_lesson_access(db, current_user, lesson)

    res = await db.execute(
        select(Poll)
        .where(Poll.lesson_id == lesson_id)
        .options(
            selectinload(Poll.options),
            selectinload(Poll.participants),
            selectinload(Poll.responses),
        )
        .order_by(Poll.opened_at.desc())
    )
    polls = res.scalars().all()

    result = []
    for poll in polls:
        if active_role == "student" and not can_student_view_poll(current_user, poll):
            continue
        result.append(await _build_poll_out(db, poll, current_user))
    return result


@router.post("/lessons/{lesson_id}", response_model=PollOut, status_code=status.HTTP_201_CREATED)
async def create_poll(
    lesson_id: uuid.UUID,
    body: PollCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lesson = await get_lesson_or_404(db, lesson_id)
    await verify_staff_lesson_access(db, current_user, lesson)
    if not lesson.polls_enabled:
        raise HTTPException(status_code=403, detail="סקרים מושבתים עבור שיעור זה")

    # Validate options
    if body.poll_type in [PollType.MULTIPLE_CHOICE, PollType.CHECKBOXES]:
        if len(body.options) < 2:
            raise HTTPException(status_code=422, detail="Multiple choice/checkbox polls need at least 2 options")
    if body.poll_type == PollType.TRUE_FALSE:
        # Override options
        body = body.model_copy(update={"options": ["נכון", "לא נכון"]})
    if body.poll_type == PollType.RATING_SCALE:
        if body.rating_min >= body.rating_max:
            raise HTTPException(status_code=422, detail="rating_min must be less than rating_max")

    now = datetime.now(timezone.utc)
    poll = Poll(
        lesson_id=lesson_id,
        course_id=lesson.course_id,
        tutorial_group_id=lesson.tutorial_group_id,
        created_by=current_user.id,
        question=body.question,
        poll_type=body.poll_type,
        visibility=body.visibility,
        rating_min=body.rating_min,
        rating_max=body.rating_max,
        status=PollStatus.OPEN,
        opened_at=now,
        auto_closed=False,
    )
    db.add(poll)
    await db.flush()

    # Create options
    for i, opt_text in enumerate(body.options):
        opt = PollOption(poll_id=poll.id, option_text=opt_text, display_order=i)
        db.add(opt)
    await db.flush()

    # Snapshot: get PRESENT students from attendance records
    present_student_ids = await get_present_students_snapshot(db, lesson_id)
    for student_id in present_student_ids:
        participant = PollParticipant(
            poll_id=poll.id,
            student_id=student_id,
            has_responded=False,
        )
        db.add(participant)
    await db.flush()

    await db.commit()
    poll = await _load_poll_or_404(db, poll.id)
    await ws_manager.broadcast_lesson(lesson_id, {"type": "poll_created", "lesson_id": str(lesson_id), "poll_id": str(poll.id)})
    return await _build_poll_out(db, poll, current_user)


@router.get("/{poll_id}", response_model=PollOut)
async def get_poll(
    poll_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    poll = await _load_poll_or_404(db, poll_id)
    lesson = await get_lesson_or_404(db, poll.lesson_id)
    active_role = getattr(current_user, "_active_role", "student")

    if active_role == "student":
        await verify_student_lesson_access(db, current_user, lesson)
        if not can_student_view_poll(current_user, poll):
            raise HTTPException(status_code=403, detail="סקר זה אינו גלוי לסטודנטים")
    else:
        await verify_staff_lesson_access(db, current_user, lesson)

    return await _build_poll_out(db, poll, current_user)


@router.post("/{poll_id}/close", response_model=PollOut)
async def close_poll(
    poll_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    poll = await _load_poll_or_404(db, poll_id)
    lesson = await get_lesson_or_404(db, poll.lesson_id)
    await verify_staff_lesson_access(db, current_user, lesson)

    if poll.status == PollStatus.CLOSED:
        raise HTTPException(status_code=400, detail="הסקר כבר סגור")

    poll.status = PollStatus.CLOSED
    poll.closed_at = datetime.now(timezone.utc)
    poll.closed_by = current_user.id
    poll.auto_closed = False
    db.add(poll)
    await db.commit()
    poll = await _load_poll_or_404(db, poll_id)
    await ws_manager.broadcast_lesson(poll.lesson_id, {"type": "poll_closed", "lesson_id": str(poll.lesson_id), "poll_id": str(poll_id)})
    return await _build_poll_out(db, poll, current_user)


@router.post("/{poll_id}/respond", response_model=PollResponseOut, status_code=status.HTTP_201_CREATED)
async def submit_response(
    poll_id: uuid.UUID,
    body: PollSubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    poll = await _load_poll_or_404(db, poll_id)
    lesson = await get_lesson_or_404(db, poll.lesson_id)

    active_role = getattr(current_user, "_active_role", "student")
    if active_role != "student":
        raise HTTPException(status_code=403, detail="רק סטודנטים יכולים להגיש תשובות לסקרים")

    await verify_student_lesson_access(db, current_user, lesson)

    if poll.status == PollStatus.CLOSED:
        raise HTTPException(status_code=400, detail="הסקר סגור ולא ניתן להגיש תשובות")

    if not can_student_view_poll(current_user, poll):
        raise HTTPException(status_code=403, detail="אין גישה לסקר זה")

    # Check if student is in participant snapshot (if snapshot exists)
    part_res = await db.execute(
        select(PollParticipant).where(
            PollParticipant.poll_id == poll_id,
            PollParticipant.student_id == current_user.id,
        )
    )
    participant = part_res.scalar_one_or_none()

    # If snapshot exists but student is NOT in it → they can still respond if enrolled,
    # but we do NOT add them to snapshot (they arrived after snapshot was taken)
    # However per Master Prompt: participant snapshot is at poll OPEN.
    # Students not in snapshot: they can still respond (open attendance doesn't block poll response).
    # They just won't trigger auto-close.

    # Check for duplicate response
    existing_res = await db.execute(
        select(PollResponse).where(
            PollResponse.poll_id == poll_id,
            PollResponse.student_id == current_user.id,
        )
    )
    if existing_res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="כבר הגשת תשובה לסקר זה")

    # Validate answers
    _validate_answers(poll, body.answers)

    now = datetime.now(timezone.utc)
    try:
        response = PollResponse(
            poll_id=poll_id,
            student_id=current_user.id,
            submitted_at=now,
        )
        db.add(response)
        await db.flush()

        for answer_input in body.answers:
            answer = PollAnswer(
                response_id=response.id,
                poll_id=poll_id,
                option_id=answer_input.option_id,
                text_answer=answer_input.text_answer,
                rating_value=answer_input.rating_value,
            )
            db.add(answer)
        await db.flush()

        # Update participant snapshot flag if student was in it
        if participant:
            participant.has_responded = True
            participant.responded_at = now
            db.add(participant)
            await db.flush()

        # Check auto-close (only triggers if snapshot exists and all responded)
        poll_obj = await _load_poll_or_404(db, poll_id)
        auto_closed = await check_auto_close(db, poll_obj)

        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="כבר הגשת תשובה לסקר זה")

    await ws_manager.broadcast_lesson(
        poll.lesson_id,
        {"type": "poll_updated", "lesson_id": str(poll.lesson_id), "poll_id": str(poll_id), "auto_closed": auto_closed},
    )
    return PollResponseOut(
        id=response.id,
        poll_id=poll_id,
        student_id=current_user.id,
        submitted_at=now,
    )


def _validate_answers(poll: Poll, answers) -> None:
    """Validate answer format matches poll type."""
    poll_type = poll.poll_type

    if poll_type == PollType.SHORT_ANSWER:
        for a in answers:
            if not a.text_answer:
                raise HTTPException(status_code=422, detail="SHORT_ANSWER polls require text_answer")
        return

    if poll_type == PollType.RATING_SCALE:
        for a in answers:
            if a.rating_value is None:
                raise HTTPException(status_code=422, detail="RATING_SCALE polls require rating_value")
            if not (poll.rating_min <= a.rating_value <= poll.rating_max):
                raise HTTPException(
                    status_code=422,
                    detail=f"rating_value must be between {poll.rating_min} and {poll.rating_max}",
                )
        return

    # Choice-based: option_id required
    if poll_type == PollType.MULTIPLE_CHOICE or poll_type == PollType.TRUE_FALSE:
        if len(answers) != 1:
            raise HTTPException(status_code=422, detail="Exactly one answer required for this poll type")

    for a in answers:
        if a.option_id is None:
            raise HTTPException(status_code=422, detail="option_id required for choice polls")
    # Validate option_id belongs to this poll
    valid_option_ids = {str(opt.id) for opt in poll.options}
    for a in answers:
        if str(a.option_id) not in valid_option_ids:
            raise HTTPException(status_code=422, detail=f"Invalid option_id: {a.option_id}")


@router.get("/{poll_id}/results", response_model=PollOut)
async def get_poll_results(
    poll_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    poll = await _load_poll_or_404(db, poll_id)
    lesson = await get_lesson_or_404(db, poll.lesson_id)
    active_role = getattr(current_user, "_active_role", "student")

    if active_role == "student":
        await verify_student_lesson_access(db, current_user, lesson)
        if not can_view_results(current_user, poll):
            raise HTTPException(status_code=403, detail="תוצאות הסקר אינן זמינות כרגע")
    else:
        await verify_staff_lesson_access(db, current_user, lesson)

    return await _build_poll_out(db, poll, current_user)
