from typing import AsyncGenerator, Optional
import uuid
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import Role, User, UserRole

security_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(auth.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed user ID in token",
        )

    query = (
        select(User)
        .where(User.id == user_id, User.is_active == True)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
    )
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or account disabled",
        )

    # Server-side validation of Project Owner status
    # Must match both DB flag and server-side environment allowlist
    is_server_verified_owner = user.is_project_owner and settings.is_project_owner(user.email)
    user.is_project_owner = is_server_verified_owner

    user_actual_roles = [ur.role.name for ur in user.user_roles]
    setattr(user, "_actual_roles", user_actual_roles)

    # Simulation mode handling (Exclusive to verified Project Owners)
    simulated_role = payload.get("simulated_role")
    active_role = payload.get("active_role")

    if is_server_verified_owner and simulated_role:
        # Verified Project Owner in simulation mode
        setattr(user, "_simulated_role", simulated_role)
        setattr(user, "_active_role", simulated_role)
        setattr(user, "_is_simulating", True)
    else:
        # Normal academic identity (or owner in standard mode)
        setattr(user, "_simulated_role", None)
        setattr(user, "_is_simulating", False)
        if active_role and active_role in user_actual_roles:
            setattr(user, "_active_role", active_role)
        elif is_server_verified_owner:
            setattr(user, "_active_role", "project_owner")
        elif "administrator" in user_actual_roles:
            setattr(user, "_active_role", "administrator")
        elif "lecturer" in user_actual_roles:
            setattr(user, "_active_role", "lecturer")
        elif "teaching_assistant" in user_actual_roles:
            setattr(user, "_active_role", "teaching_assistant")
        else:
            setattr(user, "_active_role", "student")

    return user


async def require_project_owner(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Guarantees the caller is a genuine, server-verified Project Owner.
    Even in simulation mode, the underlying identity is preserved.
    """
    if not (current_user.is_project_owner and settings.is_project_owner(current_user.email)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation requires elevated Project Owner privileges",
        )
    return current_user
