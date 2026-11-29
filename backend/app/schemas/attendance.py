from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field
from app.models.attendance import (
    AttendanceSessionStatus,
    AttendanceStatus,
    LocationCheckStatus,
    ManualRequestStatus,
    PresenceCheckStatus,
    RoundResultStatus,
    VerificationMethod,
    VerificationMode,
)


class AttendanceSessionCreate(BaseModel):
    lesson_id: uuid.UUID
    verification_mode: VerificationMode = VerificationMode.DEFAULT
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    allowed_radius_meters: float = Field(default=30.0, gt=0)
    accuracy_auto_approve_meters: float = Field(default=20.0, gt=0)
    accuracy_retry_max_meters: float = Field(default=50.0, gt=0)
    shared_qr_interval_ms: int = Field(default=500, ge=200, le=10000)
    presence_checks_enabled: bool = True
    presence_demo_mode: bool = False
    presence_interval_min_seconds: int = Field(default=300, ge=300, le=900)
    presence_interval_max_seconds: int = Field(default=900, ge=300, le=900)


class AttendanceRoundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    round_number: int
    is_active: bool
    verification_mode: VerificationMode
    opened_at: datetime
    closed_at: Optional[datetime] = None


class AttendanceSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    status: AttendanceSessionStatus
    verification_mode: VerificationMode
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    allowed_radius_meters: float
    accuracy_auto_approve_meters: float
    accuracy_retry_max_meters: float
    shared_qr_interval_ms: int
    presence_checks_enabled: bool = True
    presence_demo_mode: bool = False
    presence_interval_min_seconds: int = 300
    presence_interval_max_seconds: int = 900
    opened_at: datetime
    closed_at: Optional[datetime] = None
    rounds: List[AttendanceRoundOut] = []


class PresenceConfigUpdate(BaseModel):
    presence_checks_enabled: Optional[bool] = None
    presence_demo_mode: Optional[bool] = None
    presence_interval_min_seconds: Optional[int] = Field(default=None, ge=300, le=900)
    presence_interval_max_seconds: Optional[int] = Field(default=None, ge=300, le=900)


class AttendanceRoundCreate(BaseModel):
    verification_mode: Optional[VerificationMode] = None


class LocationVerifyRequest(BaseModel):
    round_id: uuid.UUID
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    accuracy_meters: Optional[float] = None
    unavailable_reason: Optional[str] = None


class LocationVerifyResponse(BaseModel):
    location_status: LocationCheckStatus
    distance_meters: Optional[float] = None
    accuracy_meters: Optional[float] = None
    allowed_radius_meters: float
    message_he: str
    next_step: str  # "PERSONAL_QR" | "RETRY_LOCATION" | "SHARED_QR" | "MANUAL_REQUEST"
    personal_qr_token: Optional[str] = None
    personal_qr_expires_at: Optional[datetime] = None


class PersonalQRRedeemRequest(BaseModel):
    round_id: uuid.UUID
    token_value: str


class SharedQRChallengeOut(BaseModel):
    round_id: uuid.UUID
    token_value: str
    expires_at: datetime
    rotation_interval_ms: int


class SharedQRRedeemRequest(BaseModel):
    round_id: uuid.UUID
    token_value: str


class RoundVerificationResponse(BaseModel):
    round_id: uuid.UUID
    record_id: uuid.UUID
    round_status: RoundResultStatus
    record_status: AttendanceStatus
    method_used: VerificationMethod
    verified_at: datetime
    next_presence_check_at: Optional[datetime] = None
    message_he: str


class PresenceCheckPingRequest(BaseModel):
    session_id: uuid.UUID
    network_ok: bool = True
    tab_visible: bool = True
    failure_reason: Optional[str] = None


class PresenceCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    record_id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    scheduled_for: datetime
    checked_at: Optional[datetime] = None
    status: PresenceCheckStatus
    check_method: str
    failure_reason: Optional[str] = None


class PresenceCheckResponse(BaseModel):
    check: PresenceCheckOut
    next_scheduled_for: Optional[datetime] = None
    next_interval_seconds: Optional[int] = None
    message_he: str


class ManualRequestCreate(BaseModel):
    session_id: uuid.UUID
    round_id: Optional[uuid.UUID] = None
    reason: str = Field(..., min_length=3, max_length=1000)


class ManualRequestReview(BaseModel):
    decision: str = Field(..., pattern="^(APPROVED|REJECTED)$")
    review_note: Optional[str] = None


class BatchManualRequestReview(BaseModel):
    request_ids: List[uuid.UUID] = Field(..., min_length=1)
    decision: str = Field(..., pattern="^(APPROVED|REJECTED)$")
    review_note: Optional[str] = None


class ManualRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    record_id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    student_name: Optional[str] = None
    student_email: Optional[str] = None
    round_id: Optional[uuid.UUID] = None
    reason: str
    status: ManualRequestStatus
    submitted_at: datetime
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    review_note: Optional[str] = None


class RecordOverrideRequest(BaseModel):
    status: AttendanceStatus
    reason: str = Field(..., min_length=3, max_length=1000)


class AttendanceRoundResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    round_id: uuid.UUID
    status: RoundResultStatus
    method_used: Optional[VerificationMethod] = None
    location_status: Optional[LocationCheckStatus] = None
    distance_meters: Optional[float] = None
    accuracy_meters: Optional[float] = None
    verified_at: Optional[datetime] = None


class AttendanceRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    student_name: Optional[str] = None
    student_email: Optional[str] = None
    university_id: Optional[str] = None
    status: AttendanceStatus
    entry_at: Optional[datetime] = None
    exit_at: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    is_provisional_duration: bool
    manual_override_by: Optional[uuid.UUID] = None
    manual_override_at: Optional[datetime] = None
    manual_override_reason: Optional[str] = None
    audit_history: List[Dict[str, Any]] = []
    round_results: List[AttendanceRoundResultOut] = []


class StudentAttendanceStatusOut(BaseModel):
    lesson_id: uuid.UUID
    session: Optional[AttendanceSessionOut] = None
    active_round: Optional[AttendanceRoundOut] = None
    record: Optional[AttendanceRecordOut] = None
    current_round_result: Optional[AttendanceRoundResultOut] = None
    manual_requests: List[ManualRequestOut] = []
    presence_checks: List[PresenceCheckOut] = []
