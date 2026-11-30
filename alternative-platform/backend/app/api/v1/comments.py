"""
Comments API: /api/v1/comments
"""
from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.auth import User
from app.models.polls_comments import Comment, CommentReply, ReplyVisibility
from app.schemas.polls_comments import (
    CommentCreate,
    CommentOut,
    CommentReplyCreate,
    CommentReplyOut,
)
from app.services.polls_comments_service import (
    create_notification,
    get_lesson_or_404,
    verify_comment_access,
    verify_staff_lesson_access,
)
from app.api.deps import get_current_user
from app.api.v1.ws import ws_manager

router = APIRouter(prefix="/comments", tags=["comments"])


def _serialize_reply(reply: CommentReply, current_user: User) -> CommentReplyOut:
    return CommentReplyOut(
        id=reply.id,
        comment_id=reply.comment_id,
        author_id=reply.author_id,
        author_name=reply.author.full_name if reply.author else "Unknown",
        visibility=reply.visibility,
        content=reply.content,
        created_at=reply.created_at,
    )


def _filter_replies(comment: Comment, replies: list, current_user: User) -> list:
    """Filter replies: private replies visible only to comment author, reply author, and authorized staff."""
    active_role = getattr(current_user, "_active_role", "student")
    is_staff = active_role in ["project_owner", "administrator", "lecturer", "teaching_assistant"]
    result = []
    for reply in replies:
        if reply.visibility == ReplyVisibility.PUBLIC:
            result.append(reply)
        elif reply.visibility == ReplyVisibility.PRIVATE:
            if (
                is_staff
                or comment.author_id == current_user.id
                or reply.author_id == current_user.id
            ):
                result.append(reply)
    return result


def _serialize_comment(comment: Comment, current_user: User) -> CommentOut:
    filtered_replies = _filter_replies(comment, comment.replies, current_user)
    return CommentOut(
        id=comment.id,
        lesson_id=comment.lesson_id,
        course_id=comment.course_id,
        tutorial_group_id=comment.tutorial_group_id,
        author_id=comment.author_id,
        author_name=comment.author.full_name if comment.author else "Unknown",
        category=comment.category,
        content=comment.content,
        created_at=comment.created_at,
        replies=[_serialize_reply(r, current_user) for r in filtered_replies],
    )


@router.get("/lessons/{lesson_id}", response_model=List[CommentOut])
async def list_comments(
    lesson_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lesson = await get_lesson_or_404(db, lesson_id)
    await verify_comment_access(db, current_user, lesson)

    res = await db.execute(
        select(Comment)
        .where(Comment.lesson_id == lesson_id)
        .options(
            selectinload(Comment.author),
            selectinload(Comment.replies).selectinload(CommentReply.author),
        )
        .order_by(Comment.created_at.asc())
    )
    comments = res.scalars().all()
    return [_serialize_comment(c, current_user) for c in comments]


@router.post("/lessons/{lesson_id}", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def create_comment(
    lesson_id: uuid.UUID,
    body: CommentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lesson = await get_lesson_or_404(db, lesson_id)
    await verify_comment_access(db, current_user, lesson)
    if not lesson.comments_enabled:
        raise HTTPException(status_code=403, detail="הערות מושבתות עבור שיעור זה")

    comment = Comment(
        lesson_id=lesson_id,
        course_id=lesson.course_id,
        tutorial_group_id=lesson.tutorial_group_id,
        author_id=current_user.id,
        category=body.category,
        content=body.content,
    )
    db.add(comment)
    await db.flush()
    await db.refresh(comment, ["author", "replies"])
    # reload author
    await db.refresh(comment)
    # eager-load author
    res = await db.execute(
        select(Comment)
        .where(Comment.id == comment.id)
        .options(
            selectinload(Comment.author),
            selectinload(Comment.replies).selectinload(CommentReply.author),
        )
    )
    comment = res.scalar_one()
    await db.commit()
    await ws_manager.broadcast_lesson(lesson_id, {"type": "comment_created", "lesson_id": str(lesson_id)})
    return _serialize_comment(comment, current_user)


@router.post("/{comment_id}/replies", response_model=CommentReplyOut, status_code=status.HTTP_201_CREATED)
async def reply_to_comment(
    comment_id: uuid.UUID,
    body: CommentReplyCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Load comment
    res = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = res.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    lesson = await get_lesson_or_404(db, comment.lesson_id)

    active_role = getattr(current_user, "_active_role", "student")
    # Only staff may reply
    if active_role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="רק חברי סגל רשאים להגיב על הערות",
        )
    await verify_staff_lesson_access(db, current_user, lesson)

    reply = CommentReply(
        comment_id=comment_id,
        author_id=current_user.id,
        visibility=body.visibility,
        content=body.content,
    )
    db.add(reply)
    await db.flush()

    res2 = await db.execute(
        select(CommentReply)
        .where(CommentReply.id == reply.id)
        .options(selectinload(CommentReply.author))
    )
    reply = res2.scalar_one()

    if comment.author_id != current_user.id:
        await create_notification(
            db,
            user_id=comment.author_id,
            title="תגובה חדשה על ההערה שלך",
            message=f"{current_user.full_name} הגיב להערה שלך בשיעור {lesson.title}",
            notification_type="REPLY",
            reference_id=comment.id,
        )

    await db.commit()
    await ws_manager.broadcast_lesson(lesson.id, {"type": "comment_replied", "lesson_id": str(lesson.id), "comment_id": str(comment.id)})
    return _serialize_reply(reply, current_user)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = res.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    active_role = getattr(current_user, "_active_role", "student")
    is_staff = active_role in ["project_owner", "administrator", "lecturer", "teaching_assistant"]
    if comment.author_id != current_user.id and not is_staff:
        raise HTTPException(status_code=403, detail="אין הרשאה למחוק הערה זו")

    await db.delete(comment)
    await db.commit()
