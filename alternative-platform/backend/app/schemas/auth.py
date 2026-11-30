import uuid
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class DemoLoginRequest(BaseModel):
    role_type: str  # "project_owner_sagi", "project_owner_liel", "lecturer", "ta", "student", "admin"


class DemoStudentRequest(BaseModel):
    display_name: str = Field(..., min_length=2, max_length=60)


class DemoResetRequest(BaseModel):
    confirm_text: str


class RoleSwitchRequest(BaseModel):
    target_role: str  # "student", "lecturer", "teaching_assistant", "administrator", "project_owner"


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    display_name_he: str

    class Config:
        from_attributes = True


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    university_id: Optional[str] = None
    is_active: bool
    is_project_owner: bool
    is_synthetic_demo: bool = False
    is_simulating: bool = False
    simulated_role: Optional[str] = None
    roles: List[str] = []
    active_role: str

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
