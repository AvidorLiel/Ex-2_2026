"""
Lightweight WebSocket connection manager for Stage 3 real-time Polls & Comments updates.
"""
from typing import Dict, List
import uuid
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.security import decode_access_token
from app.db.session import AsyncSessionLocal
from app.models.auth import User, UserRole
from app.services.polls_comments_service import get_lesson_or_404, verify_comment_access

router = APIRouter(prefix="/ws", tags=["websockets"])


class LessonConnectionManager:
    def __init__(self) -> None:
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, lesson_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.setdefault(lesson_id, []).append(websocket)

    def disconnect(self, lesson_id: str, websocket: WebSocket) -> None:
        conns = self.active_connections.get(lesson_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns and lesson_id in self.active_connections:
            del self.active_connections[lesson_id]

    async def broadcast_lesson(self, lesson_id: uuid.UUID, payload: dict) -> None:
        key = str(lesson_id)
        conns = list(self.active_connections.get(key, []))
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(key, ws)


ws_manager = LessonConnectionManager()


@router.websocket("/lessons/{lesson_id}")
async def lesson_websocket(
    websocket: WebSocket,
    lesson_id: uuid.UUID,
    token: str = Query(...),
):
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        await websocket.close(code=1008)
        return

    try:
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, TypeError):
        await websocket.close(code=1008)
        return

    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(User)
            .where(User.id == user_id, User.is_active == True)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
        )
        user = res.scalar_one_or_none()
        if not user:
            await websocket.close(code=1008)
            return

        active_role = payload.get("simulated_role") or payload.get("active_role") or "student"
        setattr(user, "_active_role", active_role)

        try:
            lesson = await get_lesson_or_404(db, lesson_id)
            await verify_comment_access(db, user, lesson)
        except Exception:
            await websocket.close(code=1008)
            return

    key = str(lesson_id)
    await ws_manager.connect(key, websocket)
    try:
        while True:
            # Keep connection alive; clients may send ping frames/text
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(key, websocket)
