import {
  AttendanceRecord,
  AttendanceRound,
  AttendanceSession,
  Comment,
  CommentCategory,
  Course,
  CourseStaffMember,
  CourseStudent,
  Lesson,
  LocationVerifyResponse,
  AttendanceManualRequest,
  MyCourseEnrollment,
  Notification,
  Poll,
  PollType,
  PollVisibility,
  PresenceCheckResponse,
  ReplyVisibility,
  RoundVerificationResponse,
  SharedQRChallenge,
  StaffAttendanceSessionBundle,
  StudentAttendanceStatus,
  UnreadCountResponse,
  User,
  UserRole,
  VerificationMode,
  AttendanceStatus,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

export class ApiError extends Error {
  status: number;
  data: any;

  constructor(message: string, status: number, data?: any) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

class ApiService {
  private token: string | null = null;

  constructor() {
    this.token = localStorage.getItem('ariel_access_token');
  }

  public setToken(token: string | null) {
    this.token = token;
    if (token) {
      localStorage.setItem('ariel_access_token', token);
    } else {
      localStorage.removeItem('ariel_access_token');
      localStorage.removeItem('ariel_current_user');
    }
  }

  public getToken(): string | null {
    return this.token;
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const url = `${API_BASE_URL}${endpoint}`;
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(options.headers as Record<string, string>),
    };

    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    let response: Response;
    try {
      response = await fetch(url, {
        ...options,
        headers,
      });
    } catch (networkError: any) {
      throw new ApiError(
        'שגיאת תקשורת עם שרת האוניברסיטה. אנא ודא ששרת ה-Backend פועל בכתובת http://localhost:8000.',
        0,
        networkError
      );
    }

    if (response.status === 401) {
      this.setToken(null);
      throw new ApiError('פג תוקף החיבור או שהאימות נכשל. אנא התחבר מחדש.', 401);
    }

    let data: any;
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      data = await response.json();
    } else {
      data = await response.text();
    }

    if (!response.ok) {
      const errorMsg = data?.detail || `שגיאת שרת (${response.status})`;
      throw new ApiError(errorMsg, response.status, data);
    }

    return data as T;
  }

  // --- Auth Endpoints ---
  async demoLogin(roleType: string): Promise<TokenResponse> {
    const res = await this.request<TokenResponse>('/auth/demo-login', {
      method: 'POST',
      body: JSON.stringify({ role_type: roleType }),
    });
    this.setToken(res.access_token);
    localStorage.setItem('ariel_current_user', JSON.stringify(res.user));
    return res;
  }

  async demoStudentLogin(displayName: string): Promise<TokenResponse> {
    const res = await this.request<TokenResponse>('/auth/demo-student', {
      method: 'POST',
      body: JSON.stringify({ display_name: displayName }),
    });
    this.setToken(res.access_token);
    localStorage.setItem('ariel_current_user', JSON.stringify(res.user));
    return res;
  }

  async resetDemoData(confirmText: string): Promise<{ deleted_demo_users: number }> {
    return this.request<{ deleted_demo_users: number }>('/auth/demo-reset', {
      method: 'POST',
      body: JSON.stringify({ confirm_text: confirmText }),
    });
  }

  async login(email: string, password: string): Promise<TokenResponse> {
    const res = await this.request<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    this.setToken(res.access_token);
    localStorage.setItem('ariel_current_user', JSON.stringify(res.user));
    return res;
  }

  async switchRole(targetRole: UserRole): Promise<TokenResponse> {
    const res = await this.request<TokenResponse>('/auth/switch-role', {
      method: 'POST',
      body: JSON.stringify({ target_role: targetRole }),
    });
    this.setToken(res.access_token);
    localStorage.setItem('ariel_current_user', JSON.stringify(res.user));
    return res;
  }

  async getMe(): Promise<User> {
    return this.request<User>('/auth/me');
  }

  // --- Academic Endpoints ---
  async getCourses(): Promise<Course[]> {
    return this.request<Course[]>('/academic/courses');
  }

  async createCourse(courseData: { code: string; name: string; academic_year: string; description?: string }): Promise<Course> {
    return this.request<Course>('/academic/courses', {
      method: 'POST',
      body: JSON.stringify(courseData),
    });
  }

  async getLessons(courseId: string): Promise<Lesson[]> {
    return this.request<Lesson[]>(`/academic/courses/${courseId}/lessons`);
  }

  async updateCourse(courseId: string, data: { name?: string; description?: string; is_active?: boolean }): Promise<Course> {
    return this.request<Course>(`/academic/courses/${courseId}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async updateLesson(courseId: string, lessonId: string, data: {
    title?: string;
    status?: string;
    room?: string;
    latitude?: number;
    longitude?: number;
    allowed_radius_meters?: number;
    attendance_enabled?: boolean;
    polls_enabled?: boolean;
    comments_enabled?: boolean;
    ai_summary_enabled?: boolean;
  }): Promise<Lesson> {
    return this.request<Lesson>(`/academic/courses/${courseId}/lessons/${lessonId}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  async getLessonDetail(courseId: string, lessonId: string): Promise<Lesson> {
    return this.request<Lesson>(`/academic/courses/${courseId}/lessons/${lessonId}`);
  }

  async getMyCourseEnrollment(courseId: string): Promise<MyCourseEnrollment> {
    return this.request<MyCourseEnrollment>(`/academic/courses/${courseId}/my-enrollment`);
  }

  async getCourseStaff(courseId: string): Promise<CourseStaffMember[]> {
    return this.request<CourseStaffMember[]>(`/academic/courses/${courseId}/staff`);
  }

  async getCourseStudents(courseId: string): Promise<CourseStudent[]> {
    return this.request<CourseStudent[]>(`/academic/courses/${courseId}/students`);
  }

  async createLesson(courseId: string, lessonData: any): Promise<Lesson> {
    return this.request<Lesson>(`/academic/courses/${courseId}/lessons`, {
      method: 'POST',
      body: JSON.stringify(lessonData),
    });
  }

  async transferTutorialGroup(data: {
    student_id: string;
    course_id: string;
    new_tutorial_group_id: string;
  }): Promise<any> {
    return this.request<any>('/academic/tutorial-groups/transfer', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async getStudentGroupAtTime(studentId: string, courseId: string, lessonTime: string): Promise<any> {
    return this.request<any>(
      `/academic/students/${studentId}/group-at-time?course_id=${courseId}&lesson_time=${encodeURIComponent(lessonTime)}`
    );
  }

  // --- Stage 2: Attendance Endpoints ---
  async openAttendanceSession(payload: {
    lesson_id: string;
    verification_mode: VerificationMode;
    latitude?: number;
    longitude?: number;
    allowed_radius_meters?: number;
    shared_qr_interval_ms?: number;
    presence_checks_enabled?: boolean;
    presence_demo_mode?: boolean;
    presence_interval_min_seconds?: number;
    presence_interval_max_seconds?: number;
  }): Promise<AttendanceSession> {
    return this.request<AttendanceSession>('/attendance/sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async updatePresenceConfig(
    sessionId: string,
    payload: {
      presence_checks_enabled?: boolean;
      presence_demo_mode?: boolean;
      presence_interval_min_seconds?: number;
      presence_interval_max_seconds?: number;
    }
  ): Promise<AttendanceSession> {
    return this.request<AttendanceSession>(`/attendance/sessions/${sessionId}/presence-config`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  }

  async getStaffAttendanceSession(lessonId: string, sessionId?: string): Promise<StaffAttendanceSessionBundle> {
    const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : '';
    return this.request<StaffAttendanceSessionBundle>(`/attendance/lessons/${lessonId}/session${qs}`);
  }

  async closeAttendanceSession(sessionId: string): Promise<AttendanceSession> {
    return this.request<AttendanceSession>(`/attendance/sessions/${sessionId}/close`, {
      method: 'POST',
    });
  }

  async openAttendanceRound(sessionId: string, verificationMode?: VerificationMode): Promise<AttendanceRound> {
    return this.request<AttendanceRound>(`/attendance/sessions/${sessionId}/rounds`, {
      method: 'POST',
      body: JSON.stringify({ verification_mode: verificationMode }),
    });
  }

  async closeAttendanceRound(roundId: string): Promise<AttendanceRound> {
    return this.request<AttendanceRound>(`/attendance/rounds/${roundId}/close`, {
      method: 'POST',
    });
  }

  async getSharedQrChallenge(roundId: string): Promise<SharedQRChallenge> {
    return this.request<SharedQRChallenge>(`/attendance/rounds/${roundId}/shared-qr`);
  }

  async getMyAttendanceStatus(lessonId: string): Promise<StudentAttendanceStatus> {
    return this.request<StudentAttendanceStatus>(`/attendance/lessons/${lessonId}/my-status`);
  }

  async verifyLocation(payload: {
    round_id: string;
    latitude?: number;
    longitude?: number;
    accuracy_meters?: number;
    unavailable_reason?: string;
  }): Promise<LocationVerifyResponse> {
    return this.request<LocationVerifyResponse>('/attendance/verify-location', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async redeemPersonalQr(roundId: string, tokenValue: string): Promise<RoundVerificationResponse> {
    return this.request<RoundVerificationResponse>('/attendance/redeem-personal-qr', {
      method: 'POST',
      body: JSON.stringify({ round_id: roundId, token_value: tokenValue }),
    });
  }

  async redeemSharedQr(roundId: string, tokenValue: string): Promise<RoundVerificationResponse> {
    return this.request<RoundVerificationResponse>('/attendance/redeem-shared-qr', {
      method: 'POST',
      body: JSON.stringify({ round_id: roundId, token_value: tokenValue }),
    });
  }

  async pingPresenceCheck(payload: {
    session_id: string;
    network_ok: boolean;
    tab_visible: boolean;
    failure_reason?: string;
  }): Promise<PresenceCheckResponse> {
    return this.request<PresenceCheckResponse>('/attendance/presence-checks/ping', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async submitManualRequest(payload: {
    session_id: string;
    round_id?: string;
    reason: string;
  }): Promise<AttendanceManualRequest> {
    return this.request<AttendanceManualRequest>('/attendance/manual-requests', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async reviewManualRequest(
    requestId: string,
    decision: 'APPROVED' | 'REJECTED',
    reviewNote?: string
  ): Promise<AttendanceManualRequest> {
    return this.request<AttendanceManualRequest>(`/attendance/manual-requests/${requestId}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision, review_note: reviewNote }),
    });
  }

  async batchReviewManualRequests(
    requestIds: string[],
    decision: 'APPROVED' | 'REJECTED',
    reviewNote?: string
  ): Promise<AttendanceManualRequest[]> {
    return this.request<AttendanceManualRequest[]>('/attendance/manual-requests/batch-review', {
      method: 'POST',
      body: JSON.stringify({ request_ids: requestIds, decision, review_note: reviewNote }),
    });
  }

  async overrideAttendanceRecord(
    recordId: string,
    status: AttendanceStatus,
    reason: string
  ): Promise<AttendanceRecord> {
    return this.request<AttendanceRecord>(`/attendance/records/${recordId}/override`, {
      method: 'POST',
      body: JSON.stringify({ status, reason }),
    });
  }

  // --- Stage 3: Comments ---
  async getComments(lessonId: string): Promise<Comment[]> {
    return this.request<Comment[]>(`/comments/lessons/${lessonId}`);
  }

  async createComment(lessonId: string, data: { category: CommentCategory; content: string }): Promise<Comment> {
    return this.request<Comment>(`/comments/lessons/${lessonId}`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async replyToComment(commentId: string, data: { content: string; visibility: ReplyVisibility }): Promise<any> {
    return this.request<any>(`/comments/${commentId}/replies`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async deleteComment(commentId: string): Promise<void> {
    return this.request<void>(`/comments/${commentId}`, { method: 'DELETE' });
  }

  // --- Stage 3: Polls ---
  async getPolls(lessonId: string): Promise<Poll[]> {
    return this.request<Poll[]>(`/polls/lessons/${lessonId}`);
  }

  async createPoll(lessonId: string, data: {
    lesson_id: string;
    question: string;
    poll_type: PollType;
    visibility: PollVisibility;
    options: string[];
    rating_min?: number;
    rating_max?: number;
  }): Promise<Poll> {
    return this.request<Poll>(`/polls/lessons/${lessonId}`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async closePoll(pollId: string): Promise<Poll> {
    return this.request<Poll>(`/polls/${pollId}/close`, { method: 'POST' });
  }

  async submitPollResponse(pollId: string, answers: Array<{
    option_id?: string;
    text_answer?: string;
    rating_value?: number;
  }>): Promise<any> {
    return this.request<any>(`/polls/${pollId}/respond`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    });
  }

  async getPollResults(pollId: string): Promise<Poll> {
    return this.request<Poll>(`/polls/${pollId}/results`);
  }

  async getPoll(pollId: string): Promise<Poll> {
    return this.request<Poll>(`/polls/${pollId}`);
  }

  // --- Stage 3: Notifications ---
  async getNotifications(): Promise<Notification[]> {
    return this.request<Notification[]>('/notifications/');
  }

  async getUnreadCount(): Promise<UnreadCountResponse> {
    return this.request<UnreadCountResponse>('/notifications/unread-count');
  }

  async markNotificationsRead(notificationIds: string[]): Promise<void> {
    return this.request<void>('/notifications/mark-read', {
      method: 'POST',
      body: JSON.stringify({ notification_ids: notificationIds }),
    });
  }

  async markAllNotificationsRead(): Promise<void> {
    return this.request<void>('/notifications/mark-all-read', { method: 'POST' });
  }
}

export const api = new ApiService();
