export type UserRole = 
  | 'project_owner'
  | 'administrator'
  | 'lecturer'
  | 'teaching_assistant'
  | 'student';

export interface User {
  id: string;
  email: string;
  full_name: string;
  university_id?: string;
  is_active: boolean;
  is_project_owner: boolean;
  is_synthetic_demo?: boolean;
  roles: string[];
  active_role: UserRole;
}

export interface TutorialGroup {
  id: string;
  course_id: string;
  name: string;
  room?: string;
  max_students: number;
  created_at: string;
}

export interface Course {
  id: string;
  code: string;
  name: string;
  academic_year: string;
  description?: string;
  is_active: boolean;
  created_at: string;
  tutorial_groups: TutorialGroup[];
}

export type LessonType = 'LECTURE' | 'TUTORIAL';
export type LessonStatus = 'SCHEDULED' | 'ACTIVE' | 'COMPLETED' | 'CANCELLED';

export interface Lesson {
  id: string;
  course_id: string;
  tutorial_group_id?: string;
  lesson_type: LessonType;
  title: string;
  scheduled_start_time: string;
  scheduled_end_time: string;
  actual_start_time?: string;
  actual_end_time?: string;
  status: LessonStatus;
  room?: string;
  latitude?: number;
  longitude?: number;
  allowed_radius_meters: number;
  attendance_enabled: boolean;
  polls_enabled: boolean;
  comments_enabled: boolean;
  ai_summary_enabled: boolean;
  created_at: string;
}

// Navigation
export type NavigationSection =
  | 'dashboard'
  | 'courses'
  | 'course_workspace'
  | 'lesson_workspace'
  | 'attendance'
  | 'questions'
  | 'polls'
  | 'ai_insights'
  | 'homework'
  | 'notifications'
  | 'settings';

export type LessonWorkspaceTab =
  | 'overview'
  | 'attendance'
  | 'polls'
  | 'questions'
  | 'ai_insights'
  | 'settings';

export type CourseWorkspaceTab =
  | 'overview'
  | 'lessons'
  | 'attendance'
  | 'polls'
  | 'questions'
  | 'ai_insights'
  | 'homework'
  | 'groups_staff'
  | 'settings';

export interface CourseStaffMember {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  scope: 'course' | 'tutorial_group';
  tutorial_group_id?: string;
  tutorial_group_name?: string;
}

export interface CourseStudent {
  user_id: string;
  full_name: string;
  email: string;
  university_id?: string;
  current_tutorial_group_id?: string;
  current_tutorial_group_name?: string;
  is_active: boolean;
}

export interface MyCourseEnrollment {
  course_id: string;
  current_tutorial_group_id?: string;
  current_tutorial_group_name?: string;
  is_active: boolean;
}

export interface NavItem {
  id: NavigationSection;
  label: string;
  icon: string; // lucide icon name reference — actual icon passed by Sidebar
  roles: UserRole[] | 'all'; // 'all' means every role
  badge?: number; // optional notification count
}

// ── Stage 2: Attendance Types ──────────────────────────────────────────────
export type AttendanceSessionStatus = 'OPEN' | 'CLOSED';
export type VerificationMode = 'DEFAULT' | 'SHARED_QR_FIRST' | 'QR_ONLY';
export type AttendanceStatus = 'PRESENT' | 'ABSENT' | 'LATE' | 'INCONCLUSIVE' | 'EXCUSED';
export type RoundResultStatus = 'PENDING' | 'PRESENT' | 'INCONCLUSIVE' | 'FAILED';
export type VerificationMethod = 'LOCATION_AND_PERSONAL_QR' | 'SHARED_QR' | 'MANUAL';
export type LocationCheckStatus =
  | 'APPROVED'
  | 'RETRY_NEEDED'
  | 'FALLBACK_SHARED_QR'
  | 'REJECTED_DISTANCE'
  | 'UNAVAILABLE';
export type PresenceCheckStatus = 'PENDING' | 'SUCCESS' | 'INCONCLUSIVE';
export type ManualRequestStatus = 'PENDING' | 'APPROVED' | 'REJECTED';

export interface AttendanceRound {
  id: string;
  session_id: string;
  round_number: number;
  is_active: boolean;
  verification_mode: VerificationMode;
  opened_at: string;
  closed_at?: string;
}

export interface AttendanceSession {
  id: string;
  lesson_id: string;
  status: AttendanceSessionStatus;
  verification_mode: VerificationMode;
  latitude?: number;
  longitude?: number;
  allowed_radius_meters: number;
  accuracy_auto_approve_meters: number;
  accuracy_retry_max_meters: number;
  shared_qr_interval_ms: number;
  presence_checks_enabled?: boolean;
  presence_demo_mode?: boolean;
  presence_interval_min_seconds?: number;
  presence_interval_max_seconds?: number;
  opened_at: string;
  closed_at?: string;
  rounds: AttendanceRound[];
}

export interface AttendanceRoundResult {
  id: string;
  round_id: string;
  status: RoundResultStatus;
  method_used?: VerificationMethod;
  location_status?: LocationCheckStatus;
  distance_meters?: number;
  accuracy_meters?: number;
  verified_at?: string;
}

export interface AttendanceAuditEntry {
  action: string;
  changed_by: string;
  changed_at: string;
  previous_status: string;
  new_status: string;
  reason?: string;
}

export interface AttendanceRecord {
  id: string;
  session_id: string;
  student_id: string;
  student_name?: string;
  student_email?: string;
  university_id?: string;
  status: AttendanceStatus;
  entry_at?: string;
  exit_at?: string;
  last_verified_at?: string;
  is_provisional_duration: boolean;
  manual_override_reason?: string;
  audit_history: AttendanceAuditEntry[];
  round_results: AttendanceRoundResult[];
}

export interface AttendanceManualRequest {
  id: string;
  record_id: string;
  session_id: string;
  student_id: string;
  student_name?: string;
  student_email?: string;
  round_id?: string;
  reason: string;
  status: ManualRequestStatus;
  submitted_at: string;
  reviewed_by?: string;
  reviewed_at?: string;
  review_note?: string;
}

export interface AttendancePresenceCheck {
  id: string;
  record_id: string;
  session_id: string;
  student_id: string;
  scheduled_for: string;
  checked_at?: string;
  status: PresenceCheckStatus;
  check_method: string;
  failure_reason?: string;
}

export interface StaffPresenceCheck extends AttendancePresenceCheck {
  student_name?: string;
  student_email?: string;
}

export interface StaffAttendanceSessionBundle {
  session: AttendanceSession | null;
  records: AttendanceRecord[];
  manual_requests: AttendanceManualRequest[];
  presence_checks?: StaffPresenceCheck[];
  sessions_history?: AttendanceSession[];
}

export interface StudentAttendanceStatus {
  lesson_id: string;
  session?: AttendanceSession;
  active_round?: AttendanceRound;
  record?: AttendanceRecord;
  current_round_result?: AttendanceRoundResult;
  manual_requests: AttendanceManualRequest[];
  presence_checks: AttendancePresenceCheck[];
}

export interface LocationVerifyResponse {
  location_status: LocationCheckStatus;
  distance_meters?: number;
  accuracy_meters?: number;
  allowed_radius_meters: number;
  message_he: string;
  next_step: 'PERSONAL_QR' | 'RETRY_LOCATION' | 'SHARED_QR' | 'MANUAL_REQUEST';
  personal_qr_token?: string;
  personal_qr_expires_at?: string;
}

export interface SharedQRChallenge {
  round_id: string;
  token_value: string;
  expires_at: string;
  rotation_interval_ms: number;
}

export interface RoundVerificationResponse {
  round_id: string;
  record_id: string;
  round_status: RoundResultStatus;
  record_status: AttendanceStatus;
  method_used: VerificationMethod;
  verified_at: string;
  next_presence_check_at?: string;
  message_he: string;
}

export interface PresenceCheckResponse {
  check: AttendancePresenceCheck;
  next_scheduled_for?: string;
  next_interval_seconds?: number;
  message_he: string;
}

// ── Stage 3: Comments ─────────────────────────────────────────────────────
export type CommentCategory = 'QUESTION' | 'THOUGHT' | 'REFLECTION' | 'SUGGESTION';
export type ReplyVisibility = 'PUBLIC' | 'PRIVATE';

export interface CommentReply {
  id: string;
  comment_id: string;
  author_id: string;
  author_name: string;
  visibility: ReplyVisibility;
  content: string;
  created_at: string;
}

export interface Comment {
  id: string;
  lesson_id: string;
  course_id: string;
  tutorial_group_id?: string;
  author_id: string;
  author_name: string;
  category: CommentCategory;
  content: string;
  created_at: string;
  replies: CommentReply[];
}

// ── Stage 3: Polls ────────────────────────────────────────────────────────
export type PollType = 'MULTIPLE_CHOICE' | 'CHECKBOXES' | 'TRUE_FALSE' | 'SHORT_ANSWER' | 'RATING_SCALE';
export type PollVisibility = 'LECTURER_ONLY' | 'EVERYONE';
export type PollStatus = 'OPEN' | 'CLOSED';

export interface PollOption {
  id: string;
  option_text: string;
  display_order: number;
}

export interface PollResult {
  option_id?: string;
  option_text: string;
  count: number;
  percentage: number;
}

export interface Poll {
  id: string;
  lesson_id: string;
  course_id: string;
  tutorial_group_id?: string;
  created_by?: string;
  question: string;
  poll_type: PollType;
  visibility: PollVisibility;
  status: PollStatus;
  rating_min: number;
  rating_max: number;
  opened_at: string;
  closed_at?: string;
  auto_closed: boolean;
  options: PollOption[];
  participant_count: number;
  response_count: number;
  results?: PollResult[];
  text_responses?: string[];
  rating_average?: number;
}

// ── Stage 3: Notifications ────────────────────────────────────────────────
export interface Notification {
  id: string;
  title: string;
  message: string;
  notification_type: string;
  reference_id?: string;
  is_read: boolean;
  read_at?: string;
  created_at: string;
}

export interface UnreadCountResponse {
  unread_count: number;
}

