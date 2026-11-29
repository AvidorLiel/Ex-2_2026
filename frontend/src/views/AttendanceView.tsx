import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import jsQR from 'jsqr';
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Clock,
  Edit3,
  Info,
  Loader2,
  MapPin,
  QrCode,
  RefreshCw,
  Send,
  ShieldAlert,
  UserCheck,
  WifiOff,
  XCircle,
} from 'lucide-react';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { QrMatrixDisplay } from '../components/QrMatrixDisplay';
import { api, ApiError } from '../services/api';
import {
  AttendanceManualRequest,
  AttendanceRecord,
  AttendanceStatus,
  Course,
  Lesson,
  LocationVerifyResponse,
  NavigationSection,
  SharedQRChallenge,
  StaffAttendanceSessionBundle,
  StudentAttendanceStatus,
  User,
  VerificationMode,
} from '../types';

interface AttendanceViewProps {
  currentUser: User;
  courses: Course[];
  lessons: Lesson[];
  onNavigate: (section: NavigationSection) => void;
  embedded?: boolean;
  initialLessonId?: string;
  lockedLessonId?: string;
  onSelectLesson?: (lessonId: string) => void;
}

const STATUS_LABELS_HE: Record<AttendanceStatus, { label: string; cls: string }> = {
  PRESENT: { label: 'נוכח', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  ABSENT: { label: 'נעדר', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  LATE: { label: 'איחור', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
  INCONCLUSIVE: { label: 'לא חד-משמעי', cls: 'bg-slate-100 text-slate-700 border-slate-300' },
  EXCUSED: { label: 'מאושר', cls: 'bg-blue-50 text-blue-700 border-blue-200' },
};

const ROUND_STATUS_LABELS_HE: Record<string, { label: string; cls: string }> = {
  PRESENT: { label: 'אומת בסבב', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  PENDING: { label: 'ממתין לאימות', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
  INCONCLUSIVE: { label: 'לא חד-משמעי', cls: 'bg-slate-100 text-slate-700 border-slate-300' },
  FAILED: { label: 'נכשל', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
};

const METHOD_LABELS_HE: Record<string, string> = {
  LOCATION_AND_PERSONAL_QR: 'GPS + QR אישי',
  SHARED_QR: 'QR משותף',
  MANUAL: 'אישור ידני',
};

const MODE_LABELS_HE: Record<VerificationMode, string> = {
  DEFAULT: 'GPS + QR',
  QR_ONLY: 'QR בלבד',
  SHARED_QR_FIRST: 'QR משותף תחילה (לגאסי)',
};

export const AttendanceView: React.FC<AttendanceViewProps> = ({
  currentUser,
  courses,
  lessons,
  onNavigate,
  embedded = false,
  initialLessonId = '',
  lockedLessonId = '',
  onSelectLesson,
}) => {
  const isStaff = ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'].includes(
    currentUser.active_role
  );

  const attendanceLessons = useMemo(
    () => lessons.filter((l) => l.attendance_enabled),
    [lessons]
  );

  const [selectedLessonId, setSelectedLessonId] = useState<string>(lockedLessonId || initialLessonId);
  useEffect(() => {
    if (lockedLessonId) {
      setSelectedLessonId(lockedLessonId);
    } else if (initialLessonId && attendanceLessons.some((l) => l.id === initialLessonId)) {
      setSelectedLessonId(initialLessonId);
    }
  }, [lockedLessonId, initialLessonId, attendanceLessons]);

  useEffect(() => {
    if (!selectedLessonId && attendanceLessons.length > 0) {
      const activeFirst = attendanceLessons.find((l) => l.status === 'ACTIVE') || attendanceLessons[0];
      setSelectedLessonId(activeFirst.id);
    }
  }, [attendanceLessons, selectedLessonId]);

  const selectedLesson = useMemo(
    () => attendanceLessons.find((l) => l.id === selectedLessonId) || null,
    [attendanceLessons, selectedLessonId]
  );

  const selectedCourse = useMemo(
    () => (selectedLesson ? courses.find((c) => c.id === selectedLesson.course_id) || null : null),
    [courses, selectedLesson]
  );

  // Offline / Network state
  const [isOnline, setIsOnline] = useState<boolean>(
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  // Shared loading/error/permission states
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [permissionDeniedMsg, setPermissionDeniedMsg] = useState<string | null>(null);
  const [successBanner, setSuccessBanner] = useState<string | null>(null);

  // Staff state
  const [staffBundle, setStaffBundle] = useState<StaffAttendanceSessionBundle | null>(null);
  const [selectedHistorySessionId, setSelectedHistorySessionId] = useState<string>('');
  const [selectedRoundFilterId, setSelectedRoundFilterId] = useState<string>('ALL');
  const [showNewSessionForm, setShowNewSessionForm] = useState(false);
  const [openMode, setOpenMode] = useState<VerificationMode>('DEFAULT');
  const [openRadius, setOpenRadius] = useState<number>(30);
  const [openPresenceEnabled, setOpenPresenceEnabled] = useState<boolean>(true);
  const [openPresenceDemoMode, setOpenPresenceDemoMode] = useState<boolean>(false);
  const [lecturerAnchor, setLecturerAnchor] = useState<{
    latitude: number;
    longitude: number;
    accuracy: number;
  } | null>(null);
  const [anchorLoading, setAnchorLoading] = useState(false);
  const [anchorError, setAnchorError] = useState<string | null>(null);
  const [showSharedQrProjector, setShowSharedQrProjector] = useState(false);
  const [sharedQrChallenge, setSharedQrChallenge] = useState<SharedQRChallenge | null>(null);
  const [selectedRequestIds, setSelectedRequestIds] = useState<string[]>([]);
  const [editingRecord, setEditingRecord] = useState<AttendanceRecord | null>(null);
  const [overrideStatus, setOverrideStatus] = useState<AttendanceStatus>('PRESENT');
  const [overrideReason, setOverrideReason] = useState('');

  // Student state
  const [studentStatus, setStudentStatus] = useState<StudentAttendanceStatus | null>(null);
  const [locationResult, setLocationResult] = useState<LocationVerifyResponse | null>(null);
  const [sharedQrInput, setSharedQrInput] = useState('');
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [manualReason, setManualReason] = useState('');
  const [presenceNote, setPresenceNote] = useState<string | null>(null);
  // autoSubmitQr: set to decoded token value to trigger immediate auto-submit
  const [autoSubmitQr, setAutoSubmitQr] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  // rafRef lets stopCamera cancel in-flight requestAnimationFrame scan loops
  const rafRef = useRef<number | null>(null);
  // in-flight lock: prevents double-submitting when QR is auto-decoded
  const scanSubmittingRef = useRef(false);
  const prevActiveRoundIdRef = useRef<string | undefined>(undefined);

  const stopCamera = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  }, []);

  useEffect(() => () => stopCamera(), [stopCamera]);

  const loadAttendanceData = useCallback(async (historySessionId?: string) => {
    if (!selectedLessonId) return;
    setLoading(true);
    setErrorMsg(null);
    setPermissionDeniedMsg(null);
    try {
      if (isStaff) {
        const bundle = await api.getStaffAttendanceSession(
          selectedLessonId,
          historySessionId || undefined
        );
        setStaffBundle(bundle);
        setStudentStatus(null);
      } else {
        const statusData = await api.getMyAttendanceStatus(selectedLessonId);
        setStudentStatus(statusData);
        setStaffBundle(null);
      }
    } catch (err: any) {
      if (err instanceof ApiError && err.status === 403) {
        setPermissionDeniedMsg(err.message || 'אין לך הרשאה לצפות או לנהל נוכחות עבור שיעור זה.');
      } else {
        setErrorMsg(err.message || 'שגיאה בטעינת נתוני הנוכחות');
      }
    } finally {
      setLoading(false);
    }
  }, [selectedLessonId, isStaff]);

  useEffect(() => {
    setLocationResult(null);
    setSuccessBanner(null);
    setShowSharedQrProjector(false);
    setSharedQrChallenge(null);
    setSelectedHistorySessionId('');
    setSelectedRoundFilterId('ALL');
    setShowNewSessionForm(false);
    stopCamera();
    loadAttendanceData();
  }, [loadAttendanceData, stopCamera]);

  // ── Student: Reset round-specific state whenever active_round.id changes ──
  useEffect(() => {
    const currentRoundId = studentStatus?.active_round?.id;
    if (prevActiveRoundIdRef.current !== currentRoundId) {
      if (prevActiveRoundIdRef.current !== undefined) {
        setSuccessBanner(null);
      }
      setLocationResult(null);
      setSharedQrInput('');
      setAutoSubmitQr(null);
      setCameraError(null);
      setErrorMsg(null);
      scanSubmittingRef.current = false;
      stopCamera();
      prevActiveRoundIdRef.current = currentRoundId;
    }
  }, [studentStatus?.active_round?.id, stopCamera]);

  // ── Staff: Rotating Shared QR Polling (~500ms) ─────────────────────────
  const activeStaffRound = useMemo(
    () => staffBundle?.session?.rounds.find((r) => r.is_active) || null,
    [staffBundle]
  );

  useEffect(() => {
    if (!isStaff || !showSharedQrProjector || !activeStaffRound) {
      return;
    }
    let cancelled = false;
    const intervalMs = staffBundle?.session?.shared_qr_interval_ms || 500;

    const fetchChallenge = async () => {
      try {
        const ch = await api.getSharedQrChallenge(activeStaffRound.id);
        if (!cancelled) setSharedQrChallenge(ch);
      } catch {
        // Ignore transient poll errors; next tick retries
      }
    };

    fetchChallenge();
    const timer = window.setInterval(fetchChallenge, intervalMs);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [isStaff, showSharedQrProjector, activeStaffRound, staffBundle?.session?.shared_qr_interval_ms]);

  // ── Student: Background Presence Check Timer (5-15 min, or 60s in Demo mode) ──
  useEffect(() => {
    if (
      isStaff ||
      !studentStatus?.session ||
      studentStatus.session.status !== 'OPEN' ||
      studentStatus.session.presence_checks_enabled === false ||
      studentStatus.record?.status !== 'PRESENT'
    ) {
      return;
    }

    const pendingCheck = studentStatus.presence_checks.find((c) => c.status === 'PENDING');
    if (!pendingCheck) return;

    const targetMs = new Date(pendingCheck.scheduled_for).getTime();
    const delayMs = Math.max(2000, targetMs - Date.now());

    const timer = window.setTimeout(async () => {
      try {
        const res = await api.pingPresenceCheck({
          session_id: studentStatus.session!.id,
          network_ok: navigator.onLine,
          tab_visible: !document.hidden,
          failure_reason: !navigator.onLine
            ? 'browser_offline'
            : document.hidden
            ? 'tab_backgrounded'
            : undefined,
        });
        setPresenceNote(res.message_he);
        loadAttendanceData();
      } catch {
        setPresenceNote('בדיקת נוכחות ברקע נכשלה עקב רשת — הסטטוס נותר לא חד-משמעי (אינו היעדרות).');
      }
    }, delayMs);

    return () => window.clearTimeout(timer);
  }, [isStaff, studentStatus, loadAttendanceData]);

  // ── Student: Auto-submit after camera decodes a Shared QR ───────────────
  useEffect(() => {
    if (!autoSubmitQr || !studentStatus?.active_round || actionLoading) return;
    setAutoSubmitQr(null);
    // Auto-submit without waiting for user button click
    const submit = async () => {
      setActionLoading(true);
      setErrorMsg(null);
      try {
        const res = await api.redeemSharedQr(studentStatus.active_round!.id, autoSubmitQr);
        setSuccessBanner(res.message_he);
        setSharedQrInput('');
        await loadAttendanceData();
      } catch (err: any) {
        setErrorMsg(err.message || 'קוד ה-QR המשותף אינו תקין או שפג תוקפו');
      } finally {
        setActionLoading(false);
        scanSubmittingRef.current = false;
      }
    };
    submit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoSubmitQr]);

  // ── Staff Actions ─────────────────────────────────────────────────────
  const handleCaptureLecturerAnchor = () => {
    setAnchorError(null);
    if (!navigator.geolocation) {
      setAnchorError('הדפדפן אינו תומך בשירותי מיקום (GPS). בחר מצב "QR בלבד" או הפעל GPS.');
      return;
    }
    setAnchorLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLecturerAnchor({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
        });
        setAnchorLoading(false);
      },
      (geoErr) => {
        setAnchorError(
          `לא ניתן לקלוט מיקום נוכחי מהמכשיר (${geoErr.message || 'הרשאה נדחתה'}). ניתן לבחור מצב "QR בלבד" או לאשר הרשאת מיקום.`
        );
        setAnchorLoading(false);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleOpenSession = async () => {
    if (!selectedLesson) return;
    if (openMode !== 'QR_ONLY' && !lecturerAnchor) {
      setErrorMsg('במצב GPS + QR יש לדגום תחילה את מיקום המכשיר הנוכחי של המרצה/מתרגל כעוגן הכיתה.');
      return;
    }
    setActionLoading(true);
    setErrorMsg(null);
    setSuccessBanner(null);
    try {
      await api.openAttendanceSession({
        lesson_id: selectedLesson.id,
        verification_mode: openMode,
        latitude: openMode === 'QR_ONLY' ? undefined : lecturerAnchor?.latitude,
        longitude: openMode === 'QR_ONLY' ? undefined : lecturerAnchor?.longitude,
        allowed_radius_meters: openRadius,
        shared_qr_interval_ms: 500,
        presence_checks_enabled: openPresenceEnabled,
        presence_demo_mode: openPresenceDemoMode,
      });
      setSuccessBanner('מפגש הנוכחות וסבב 1 נפתחו בהצלחה.');
      setShowNewSessionForm(false);
      setSelectedHistorySessionId('');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בפתיחת מפגש נוכחות');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleCloseSession = async () => {
    if (!staffBundle?.session) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.closeAttendanceSession(staffBundle.session.id);
      setShowSharedQrProjector(false);
      setSuccessBanner('מפגש הנוכחות נסגר. זמני יציאה משוערים סומנו כזמניים.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בסגירת מפגש נוכחות');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleCloseRound = async (roundId: string) => {
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.closeAttendanceRound(roundId);
      setShowSharedQrProjector(false);
      setSuccessBanner('הסבב הפעיל נסגר.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בסגירת הסבב');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleOpenNewRound = async (mode: VerificationMode) => {
    if (!staffBundle?.session) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.openAttendanceRound(staffBundle.session.id, mode);
      setSuccessBanner('נפתח סבב נוכחות חדש.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בפתיחת סבב חדש');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleUpdatePresenceConfig = async (patch: {
    presence_checks_enabled?: boolean;
    presence_demo_mode?: boolean;
  }) => {
    if (!staffBundle?.session) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.updatePresenceConfig(staffBundle.session.id, patch);
      setSuccessBanner('הגדרות בדיקות הנוכחות התקופתיות עודכנו.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בעדכון הגדרות בדיקת הנוכחות');
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewManualRequest = async (reqId: string, decision: 'APPROVED' | 'REJECTED') => {
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.reviewManualRequest(reqId, decision);
      setSuccessBanner(decision === 'APPROVED' ? 'הבקשה אושרה.' : 'הבקשה נדחתה.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בעדכון הבקשה');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleBatchReview = async (decision: 'APPROVED' | 'REJECTED') => {
    if (selectedRequestIds.length === 0) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.batchReviewManualRequests(selectedRequestIds, decision);
      setSelectedRequestIds([]);
      setSuccessBanner(
        decision === 'APPROVED' ? 'הבקשות הנבחרות אושרו בהצלחה.' : 'הבקשות הנבחרות נדחו.'
      );
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בעדכון אצווה');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleOverrideSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingRecord || overrideReason.trim().length < 3) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.overrideAttendanceRecord(editingRecord.id, overrideStatus, overrideReason.trim());
      setEditingRecord(null);
      setOverrideReason('');
      setSuccessBanner('רשומת הנוכחות עודכנה ונשמרה בהיסטוריית הביקורת.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בעדכון רשומת נוכחות');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  // ── Student Actions ───────────────────────────────────────────────────
  const handleVerifyLocation = () => {
    if (!studentStatus?.active_round) return;
    setActionLoading(true);
    setErrorMsg(null);
    setSuccessBanner(null);

    const submitCoords = async (payload: {
      latitude?: number;
      longitude?: number;
      accuracy_meters?: number;
      unavailable_reason?: string;
    }) => {
      try {
        const res = await api.verifyLocation({
          round_id: studentStatus.active_round!.id,
          ...payload,
        });
        setLocationResult(res);
      } catch (err: any) {
        setErrorMsg(err.message || 'שגיאה באימות המיקום');
      } finally {
        setActionLoading(false);
      }
    };

    if (!navigator.geolocation) {
      submitCoords({ unavailable_reason: 'geolocation_not_supported' });
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        submitCoords({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_meters: pos.coords.accuracy,
        });
      },
      (geoErr) => {
        submitCoords({ unavailable_reason: geoErr.message || 'geolocation_denied' });
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleRedeemPersonalQr = async () => {
    if (!studentStatus?.active_round || !locationResult?.personal_qr_token) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.redeemPersonalQr(
        studentStatus.active_round.id,
        locationResult.personal_qr_token
      );
      setSuccessBanner(res.message_he);
      setLocationResult(null);
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה באימות QR אישי');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleStartCameraScanner = async () => {
    setCameraError(null);
    scanSubmittingRef.current = false;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('הדפדפן אינו תומך בגישה למצלמה. ניתן להזין את קוד האתגר ידנית.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
      });
      streamRef.current = stream;

      // Attach stream to video element immediately — the <video> is always mounted
      // (visibility toggled via CSS) so videoRef.current is never null here.
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      setCameraActive(true);

      // Use native BarcodeDetector if available, otherwise fall back to jsQR via offscreen canvas
      const hasBarcodeDetector = 'BarcodeDetector' in window;
      const detector = hasBarcodeDetector
        ? new (window as any).BarcodeDetector({ formats: ['qr_code'] })
        : null;
      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('2d', { willReadFrequently: true });

      const scanTick = async () => {
        if (!streamRef.current || !videoRef.current) return;
        const video = videoRef.current;
        if (video.readyState >= 2 && video.videoWidth > 0 && video.videoHeight > 0) {
          try {
            let decoded: string | null = null;
            if (detector) {
              const codes = await detector.detect(video);
              if (codes.length > 0 && codes[0].rawValue) decoded = codes[0].rawValue;
            } else if (ctx) {
              // Downscale to max 480px wide so jsQR decodes in ~3-5ms on mobile CPUs
              const scale = Math.min(1, 480 / video.videoWidth);
              const w = Math.max(1, Math.round(video.videoWidth * scale));
              const h = Math.max(1, Math.round(video.videoHeight * scale));
              if (canvas.width !== w || canvas.height !== h) {
                canvas.width = w;
                canvas.height = h;
              }
              ctx.drawImage(video, 0, 0, w, h);
              const imgData = ctx.getImageData(0, 0, w, h);
              const result = jsQR(imgData.data, w, h, { inversionAttempts: 'dontInvert' });
              if (result?.data) decoded = result.data;
            }
            if (decoded && !scanSubmittingRef.current) {
              scanSubmittingRef.current = true;
              stopCamera();
              setSharedQrInput(decoded);
              // Auto-submit immediately — no manual button click needed
              setAutoSubmitQr(decoded);
              return;
            }
          } catch {
            // continue scanning next frame
          }
        }
        if (streamRef.current) {
          rafRef.current = window.requestAnimationFrame(scanTick);
        }
      };
      rafRef.current = window.requestAnimationFrame(scanTick);
    } catch {
      setCameraError('לא ניתנה הרשאת מצלמה או שאין מצלמה זמינה. ניתן להזין את קוד ה-QR ידנית.');
    }
  };

  const handleRedeemSharedQr = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!studentStatus?.active_round || !sharedQrInput.trim()) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.redeemSharedQr(studentStatus.active_round.id, sharedQrInput.trim());
      setSuccessBanner(res.message_he);
      setSharedQrInput('');
      stopCamera();
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'קוד ה-QR המשותף אינו תקין או שפג תוקפו');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleSubmitManualRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!studentStatus?.session || manualReason.trim().length < 3) return;
    setActionLoading(true);
    setErrorMsg(null);
    try {
      await api.submitManualRequest({
        session_id: studentStatus.session.id,
        round_id: studentStatus.active_round?.id,
        reason: manualReason.trim(),
      });
      setManualReason('');
      setSuccessBanner('בקשת האימות הידנית נשלחה לסגל ותישאר זמינה לבדיקה גם לאחר סגירת הסבב.');
      await loadAttendanceData();
    } catch (err: any) {
      setErrorMsg(err.message || 'שגיאה בשליחת הבקשה הידנית');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  const handleManualPresencePing = async () => {
    if (!studentStatus?.session) return;
    setActionLoading(true);
    try {
      const res = await api.pingPresenceCheck({
        session_id: studentStatus.session.id,
        network_ok: isOnline,
        tab_visible: !document.hidden,
      });
      setPresenceNote(res.message_he);
      await loadAttendanceData();
    } catch (err: any) {
      setPresenceNote('תקלת תקשורת בבדיקת נוכחות — נרשם כלא חד-משמעי (אינו היעדרות).');
    } finally {
      setActionLoading(false);
      scanSubmittingRef.current = false;
    }
  };

  return (
    <div className="space-y-6">
      {!embedded && <Breadcrumbs items={[{ label: 'נוכחות חכמה' }]} onNavigate={onNavigate} />}

      {/* Offline Banner */}
      {!isOnline && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex items-start gap-3 text-amber-900">
          <WifiOff className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
          <div className="text-sm">
            <p className="font-bold">אין חיבור רשת פעיל כרגע</p>
            <p className="text-xs mt-1 text-amber-800">
              תקלות רשת או מגבלות דפדפן לעולם אינן גורמות לסימון היעדרות אוטומטי. נסה שוב כשהחיבור יתחדש.
            </p>
          </div>
        </div>
      )}

      {/* Header & Lesson Selector (hidden when locked to a Lesson Workspace) */}
      {!lockedLessonId ? (
      <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 sm:p-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-ariel-navy flex items-center gap-2">
              <QrCode className="w-6 h-6 text-emerald-600" />
              מערכת נוכחות חכמה
            </h2>
            <p className="text-sm text-slate-500 mt-1">
              {isStaff
                ? 'פתיחת מפגשי נוכחות, הקרנת QR משותף מתחלף, אישור בקשות ותיקונים ידניים'
                : 'אימות נוכחות מהיר באמצעות מיקום, QR אישי, QR משותף או בקשה ידנית'}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={selectedLessonId}
              onChange={(e) => {
                setSelectedLessonId(e.target.value);
                onSelectLesson?.(e.target.value);
              }}
              className="px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-ariel-accent min-w-[240px]"
            >
              {attendanceLessons.length === 0 && <option value="">אין שיעורים זמינים</option>}
              {attendanceLessons.map((lesson) => {
                const course = courses.find((c) => c.id === lesson.course_id);
                return (
                  <option key={lesson.id} value={lesson.id}>
                    {course ? `${course.code} — ` : ''}
                    {lesson.title} ({lesson.lesson_type === 'LECTURE' ? 'הרצאה' : 'תרגול'})
                  </option>
                );
              })}
            </select>
            <button
              onClick={() => loadAttendanceData(selectedHistorySessionId)}
              disabled={loading}
              className="p-2 min-w-[40px] min-h-[40px] flex items-center justify-center rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-600"
              title="רענן נתונים"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {selectedLesson && (
          <div className="mt-4 pt-4 border-t border-slate-100 flex flex-wrap gap-3 text-xs text-slate-600">
            <span className="px-2.5 py-1 rounded-lg bg-slate-100 font-medium">
              סוג: {selectedLesson.lesson_type === 'LECTURE' ? 'הרצאה' : 'תרגול'}
            </span>
            {selectedCourse && (
              <span className="px-2.5 py-1 rounded-lg bg-slate-100 font-medium">
                קורס: <bdi>{selectedCourse.code}</bdi> — {selectedCourse.name}
              </span>
            )}
            {selectedLesson.room && (
              <span className="px-2.5 py-1 rounded-lg bg-slate-100 font-medium">
                חדר: <bdi>{selectedLesson.room}</bdi>
              </span>
            )}
            <span className="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 font-medium">
              רדיוס מותר: <bdi>{selectedLesson.allowed_radius_meters}m</bdi>
            </span>
          </div>
        )}
      </div>
      ) : (
        <div className="flex items-center justify-between gap-2 bg-white rounded-xl border border-slate-200/90 px-4 py-2.5">
          <div className="flex items-center gap-2 text-xs text-slate-600">
            <QrCode className="w-4 h-4 text-emerald-600" />
            <span className="font-semibold text-slate-800">נוכחות בשיעור</span>
            {selectedLesson && (
              <span className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-medium">
                רדיוס: <bdi>{selectedLesson.allowed_radius_meters}m</bdi>
              </span>
            )}
          </div>
          <button
            onClick={() => loadAttendanceData(selectedHistorySessionId)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 min-h-[40px] rounded-lg border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-600"
            title="רענן נתונים"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            רענן
          </button>
        </div>
      )}

      {/* Status Banners */}
      {errorMsg && (
        <div className="bg-rose-50 border border-rose-200 rounded-xl p-4 flex items-center justify-between gap-3 text-rose-800 text-sm">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-600 flex-shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            onClick={() => loadAttendanceData(selectedHistorySessionId)}
            className="px-3 py-1.5 min-h-[36px] rounded-lg bg-rose-100 hover:bg-rose-200 text-xs font-bold"
          >
            נסה שוב
          </button>
        </div>
      )}

      {successBanner && (
        <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-4 flex items-center gap-2 text-emerald-800 text-sm">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
          <span>{successBanner}</span>
        </div>
      )}

      {permissionDeniedMsg && (
        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-8 text-center space-y-2">
          <ShieldAlert className="w-10 h-10 text-amber-600 mx-auto" />
          <h3 className="font-bold text-amber-900">הגישה נדחתה (הרשאות שרת)</h3>
          <p className="text-sm text-amber-800 max-w-md mx-auto">{permissionDeniedMsg}</p>
        </div>
      )}

      {loading && !permissionDeniedMsg && (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-slate-500">
          <Loader2 className="w-7 h-7 animate-spin text-ariel-accent mx-auto mb-2" />
          <p className="text-sm">טוען נתוני נוכחות...</p>
        </div>
      )}

      {/* ────────────────── STAFF VIEW (Lecturer / TA / Admin / PO) ────────────────── */}
      {!loading && !permissionDeniedMsg && isStaff && selectedLesson && staffBundle && (
        <div className="space-y-6">
          {/* Historical Session Switcher when multiple sessions exist for this lesson */}
          {staffBundle.sessions_history && staffBundle.sessions_history.length > 1 && (
            <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="text-xs font-semibold text-slate-700">
                היסטוריית מפגשים לשיעור זה ({staffBundle.sessions_history.length}):
              </div>
              <select
                aria-label="בחר מפגש נוכחות היסטורי"
                value={staffBundle.session?.id || ''}
                onChange={(e) => {
                  setSelectedHistorySessionId(e.target.value);
                  setSelectedRoundFilterId('ALL');
                  loadAttendanceData(e.target.value);
                }}
                className="w-full sm:w-auto px-3 py-2 min-h-[40px] text-xs font-medium bg-slate-50 border border-slate-200 rounded-xl"
              >
                {staffBundle.sessions_history.map((s, idx) => (
                  <option key={s.id} value={s.id}>
                    מפגש #{staffBundle.sessions_history!.length - idx} —{' '}
                    {s.status === 'OPEN' ? 'פתוח כעת' : 'סגור'} (
                    {new Date(s.opened_at).toLocaleString('he-IL', {
                      dateStyle: 'short',
                      timeStyle: 'short',
                    })}
                    )
                  </option>
                ))}
              </select>
            </div>
          )}

          {(!staffBundle.session || showNewSessionForm) ? (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 sm:p-6 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-base font-bold text-ariel-navy">
                  {staffBundle.session ? 'פתיחת מפגש נוכחות חדש לשיעור' : 'פתיחת מפגש נוכחות לשיעור'}
                </h3>
                {staffBundle.session && (
                  <button
                    type="button"
                    onClick={() => setShowNewSessionForm(false)}
                    className="px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg"
                  >
                    ביטול
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">
                    שיטת אימות למפגש
                  </label>
                  <select
                    value={openMode}
                    onChange={(e) => setOpenMode(e.target.value as VerificationMode)}
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl bg-slate-50"
                  >
                    <option value="DEFAULT">GPS + QR: אימות מיקום הכיתה ← QR אישי (עם גיבוי QR משותף)</option>
                    <option value="QR_ONLY">QR בלבד (ללא בקשת מיקום GPS)</option>
                  </select>
                </div>
                {openMode !== 'QR_ONLY' && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1">
                      רדיוס מיקום מותר (מטרים)
                    </label>
                    <input
                      type="number"
                      min={5}
                      max={500}
                      value={openRadius}
                      onChange={(e) => setOpenRadius(Number(e.target.value))}
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl bg-slate-50"
                    />
                  </div>
                )}
              </div>

              {openMode === 'QR_ONLY' ? (
                <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900">
                  מצב <strong>QR בלבד</strong>: המערכת תקרין QR משותף מתחלף (~500ms) ולא תבקש הרשאת מיקום (GPS) מהסטודנטים.
                </div>
              ) : (
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-bold text-slate-800">עוגן מיקום הכיתה (GPS מהמכשיר הנוכחי)</p>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        נדרש לקלוט את מיקומך הנוכחי בכיתה — המערכת אינה משתמשת בקואורדינטות קבועות מראש.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={handleCaptureLecturerAnchor}
                      disabled={anchorLoading}
                      className="px-3.5 py-2 bg-ariel-accent hover:bg-blue-700 text-white text-xs font-bold rounded-xl inline-flex items-center gap-1.5 disabled:opacity-50"
                    >
                      {anchorLoading ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <MapPin className="w-3.5 h-3.5" />
                      )}
                      {lecturerAnchor ? 'רענן מיקום נוכחי' : 'דגום מיקום נוכחי'}
                    </button>
                  </div>
                  {lecturerAnchor && (
                    <p className="text-xs text-emerald-700 font-semibold">
                      נקלט עוגן כיתה: <bdi>{lecturerAnchor.latitude.toFixed(5)}, {lecturerAnchor.longitude.toFixed(5)}</bdi> (דיוק: <bdi>{Math.round(lecturerAnchor.accuracy)}m</bdi>)
                    </p>
                  )}
                  {anchorError && <p className="text-xs text-rose-700 font-medium">{anchorError}</p>}
                </div>
              )}

              {/* Presence Checks Configuration */}
              <div className="p-4 rounded-xl bg-blue-50/60 border border-blue-200 space-y-2.5">
                <label className="flex items-center gap-2 text-xs font-bold text-blue-950 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={openPresenceEnabled}
                    onChange={(e) => setOpenPresenceEnabled(e.target.checked)}
                    className="rounded"
                  />
                  הפעל בדיקות נוכחות תקופתיות ברקע (ברירת מחדל: אקראי כל 5–15 דקות)
                </label>
                {openPresenceEnabled && (
                  <label className="flex items-center gap-2 text-xs text-blue-900 cursor-pointer pr-5">
                    <input
                      type="checkbox"
                      checked={openPresenceDemoMode}
                      onChange={(e) => setOpenPresenceDemoMode(e.target.checked)}
                      className="rounded"
                    />
                    מצב בדיקת דמו מואץ (60 שניות — לבדיקות פיתוח/דמו בלבד, חסום בייצור)
                  </label>
                )}
              </div>

              <button
                onClick={handleOpenSession}
                disabled={actionLoading || (openMode !== 'QR_ONLY' && !lecturerAnchor)}
                className="w-full sm:w-auto px-5 py-3 min-h-[44px] bg-ariel-navy hover:bg-slate-800 text-white text-sm font-bold rounded-xl transition-colors disabled:opacity-50"
              >
                {actionLoading ? 'פותח מפגש...' : 'פתח מפגש נוכחות + סבב 1'}
              </button>
            </div>
          ) : (
            <>
              {/* Session Control Bar */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-4 sm:p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span
                      className={`px-3 py-1 rounded-full text-xs font-bold border ${
                        staffBundle.session.status === 'OPEN'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : 'bg-slate-100 text-slate-700 border-slate-200'
                      }`}
                    >
                      {staffBundle.session.status === 'OPEN' ? 'מפגש פתוח' : 'מפגש סגור'}
                    </span>
                    <span className="text-sm text-slate-600">
                      סבבים: <strong>{staffBundle.session.rounds.length}</strong>
                      {activeStaffRound && (
                        <span className="mr-2 text-emerald-700 font-semibold">
                          (סבב {activeStaffRound.round_number} פעיל)
                        </span>
                      )}
                    </span>
                  </div>

                  {staffBundle.session.status === 'CLOSED' && (
                    <button
                      onClick={() => setShowNewSessionForm(true)}
                      className="w-full sm:w-auto px-4 py-2.5 min-h-[44px] bg-ariel-navy hover:bg-slate-800 text-white text-xs font-bold rounded-xl transition-colors"
                    >
                      פתח מפגש נוכחות חדש
                    </button>
                  )}

                  {staffBundle.session.status === 'OPEN' && (
                    <div className="flex flex-wrap items-center gap-2">
                      {activeStaffRound ? (
                        <>
                          <button
                            onClick={() => setShowSharedQrProjector((v) => !v)}
                            className="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl flex items-center gap-1.5"
                          >
                            <QrCode className="w-4 h-4" />
                            {showSharedQrProjector ? 'הסתר QR משותף' : 'הצג QR משותף מתחלף (~500ms)'}
                          </button>
                          <button
                            onClick={() => handleCloseRound(activeStaffRound.id)}
                            disabled={actionLoading}
                            className="px-3.5 py-2 bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-bold rounded-xl"
                          >
                            סגור סבב {activeStaffRound.round_number}
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            onClick={() => handleOpenNewRound('QR_ONLY')}
                            disabled={actionLoading}
                            className="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl"
                          >
                            פתח סבב (QR בלבד)
                          </button>
                          <button
                            onClick={() => handleOpenNewRound('DEFAULT')}
                            disabled={actionLoading}
                            className="px-3.5 py-2 bg-ariel-accent hover:bg-blue-700 text-white text-xs font-bold rounded-xl"
                          >
                            פתח סבב נוסף (GPS + QR)
                          </button>
                        </>
                      )}

                      <button
                        onClick={handleCloseSession}
                        disabled={actionLoading}
                        className="px-3.5 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-xl"
                      >
                        סגור מפגש נוכחות
                      </button>
                    </div>
                  )}
                </div>

                {/* Shared QR Rotating Projector */}
                {showSharedQrProjector && activeStaffRound && sharedQrChallenge && (
                  <div className="mt-4 p-6 bg-slate-50 border border-slate-200 rounded-2xl flex flex-col items-center text-center gap-3">
                    <p className="text-sm font-bold text-ariel-navy">
                      קוד QR משותף מתחלף — סבב {activeStaffRound.round_number} (קצב רענון:{' '}
                      <bdi>{sharedQrChallenge.rotation_interval_ms}ms</bdi>)
                    </p>
                    <QrMatrixDisplay
                      value={sharedQrChallenge.token_value}
                      size={220}
                      label={sharedQrChallenge.token_value}
                    />
                    <p className="text-xs text-slate-500">
                      סטודנטים סורקים קוד זה באמצעות המצלמה בדפדפן. אתגרים שפג תוקפם נדחים בשרת.
                    </p>
                  </div>
                )}
              </div>

              {/* Manual Verification Requests */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-base font-bold text-ariel-navy">
                    בקשות אימות ידני ({staffBundle.manual_requests.length})
                  </h3>
                  {selectedRequestIds.length > 0 && (
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleBatchReview('APPROVED')}
                        disabled={actionLoading}
                        className="px-3 py-1.5 bg-emerald-600 text-white text-xs font-bold rounded-lg"
                      >
                        אשר נבחרים ({selectedRequestIds.length})
                      </button>
                      <button
                        onClick={() => handleBatchReview('REJECTED')}
                        disabled={actionLoading}
                        className="px-3 py-1.5 bg-rose-600 text-white text-xs font-bold rounded-lg"
                      >
                        דחה נבחרים ({selectedRequestIds.length})
                      </button>
                    </div>
                  )}
                </div>

                {staffBundle.manual_requests.length === 0 ? (
                  <p className="text-sm text-slate-500">אין בקשות אימות ידני עבור מפגש זה.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {staffBundle.manual_requests.map((mr: AttendanceManualRequest) => (
                      <div
                        key={mr.id}
                        className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                      >
                        <div className="flex items-start gap-3">
                          {mr.status === 'PENDING' && (
                            <input
                              type="checkbox"
                              checked={selectedRequestIds.includes(mr.id)}
                              onChange={(e) =>
                                setSelectedRequestIds((prev) =>
                                  e.target.checked
                                    ? [...prev, mr.id]
                                    : prev.filter((id) => id !== mr.id)
                                )
                              }
                              className="mt-1 rounded"
                            />
                          )}
                          <div>
                            <p className="text-sm font-bold text-slate-800">
                              {mr.student_name || mr.student_email || mr.student_id}
                            </p>
                            <p className="text-xs text-slate-600 mt-0.5">{mr.reason}</p>
                            <p className="text-[11px] text-slate-400 mt-0.5">
                              נשלח: <bdi>{new Date(mr.submitted_at).toLocaleTimeString('he-IL')}</bdi>
                            </p>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {mr.status === 'PENDING' ? (
                            <>
                              <button
                                onClick={() => handleReviewManualRequest(mr.id, 'APPROVED')}
                                disabled={actionLoading}
                                className="px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-xs font-bold flex items-center gap-1"
                              >
                                <CheckCircle2 className="w-3.5 h-3.5" />
                                אשר
                              </button>
                              <button
                                onClick={() => handleReviewManualRequest(mr.id, 'REJECTED')}
                                disabled={actionLoading}
                                className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg text-xs font-bold flex items-center gap-1"
                              >
                                <XCircle className="w-3.5 h-3.5" />
                                דחה
                              </button>
                            </>
                          ) : (
                            <span
                              className={`px-2.5 py-1 rounded-full text-xs font-bold ${
                                mr.status === 'APPROVED'
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : 'bg-rose-50 text-rose-700'
                              }`}
                            >
                              {mr.status === 'APPROVED' ? 'אושר' : 'נדחה'}
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Presence Checks Panel (Lecturer Visibility & Controls) */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <div>
                    <h3 className="text-base font-bold text-ariel-navy flex items-center gap-2">
                      <Clock className="w-4 h-4 text-blue-600" />
                      בדיקות נוכחות תקופתיות (Presence Checks)
                    </h3>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {staffBundle.session.presence_checks_enabled === false
                        ? 'מושבתות עבור מפגש זה.'
                        : staffBundle.session.presence_demo_mode
                        ? 'מופעל — מצב בדיקת דמו מואץ (כל 60 שניות).'
                        : `מופעל — טווח אקראי של ${Math.round(
                            (staffBundle.session.presence_interval_min_seconds || 300) / 60
                          )}–${Math.round(
                            (staffBundle.session.presence_interval_max_seconds || 900) / 60
                          )} דקות. כשלי רשת אינם מסומנים כהיעדרות.`}
                    </p>
                  </div>

                  {staffBundle.session.status === 'OPEN' && (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          handleUpdatePresenceConfig({
                            presence_checks_enabled: staffBundle.session!.presence_checks_enabled === false,
                          })
                        }
                        disabled={actionLoading}
                        className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${
                          staffBundle.session.presence_checks_enabled === false
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                            : 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100'
                        }`}
                      >
                        {staffBundle.session.presence_checks_enabled === false
                          ? 'הפעל בדיקות נוכחות'
                          : 'השהה בדיקות נוכחות'}
                      </button>
                      {staffBundle.session.presence_checks_enabled !== false && (
                        <button
                          type="button"
                          onClick={() =>
                            handleUpdatePresenceConfig({
                              presence_demo_mode: !staffBundle.session!.presence_demo_mode,
                            })
                          }
                          disabled={actionLoading}
                          className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${
                            staffBundle.session.presence_demo_mode
                              ? 'bg-purple-600 text-white border-purple-600'
                              : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                          }`}
                        >
                          {staffBundle.session.presence_demo_mode
                            ? 'כבה מצב דמו (60s)'
                            : 'הפעל מצב דמו (60s)'}
                        </button>
                      )}
                    </div>
                  )}
                </div>

                {!staffBundle.presence_checks || staffBundle.presence_checks.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    טרם נוצרו בדיקות נוכחות תקופתיות במפגש זה (נוצרות אוטומטית לאחר אימות סטודנט).
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-right">
                      <thead className="text-slate-500 border-b border-slate-200">
                        <tr>
                          <th className="py-2 px-2.5">סטודנט</th>
                          <th className="py-2 px-2.5">נשלח / מתוזמן</th>
                          <th className="py-2 px-2.5">תגובה התקבלה</th>
                          <th className="py-2 px-2.5">סטטוס</th>
                          <th className="py-2 px-2.5">הערה / סיבה</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {staffBundle.presence_checks.map((pc) => {
                          const isOverduePending =
                            pc.status === 'PENDING' && new Date(pc.scheduled_for).getTime() < Date.now() - 15000;
                          return (
                            <tr key={pc.id} className="hover:bg-slate-50/70">
                              <td className="py-2 px-2.5 font-semibold text-slate-800">
                                {pc.student_name || pc.student_email || pc.student_id}
                              </td>
                              <td className="py-2 px-2.5 text-slate-600">
                                <bdi>{new Date(pc.scheduled_for).toLocaleTimeString('he-IL')}</bdi>
                              </td>
                              <td className="py-2 px-2.5 text-slate-600">
                                {pc.checked_at ? (
                                  <bdi>{new Date(pc.checked_at).toLocaleTimeString('he-IL')}</bdi>
                                ) : (
                                  '—'
                                )}
                              </td>
                              <td className="py-2 px-2.5">
                                <span
                                  className={`inline-flex px-2 py-0.5 rounded-full text-[11px] font-bold border ${
                                    pc.status === 'SUCCESS'
                                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                      : pc.status === 'INCONCLUSIVE'
                                      ? 'bg-amber-50 text-amber-800 border-amber-200'
                                      : isOverduePending
                                      ? 'bg-rose-50 text-rose-700 border-rose-200'
                                      : 'bg-slate-100 text-slate-600 border-slate-200'
                                  }`}
                                >
                                  {pc.status === 'SUCCESS'
                                    ? 'התקבלה תגובה'
                                    : pc.status === 'INCONCLUSIVE'
                                    ? 'לא חד-משמעי'
                                    : isOverduePending
                                    ? 'טרם התקבלה תגובה'
                                    : 'ממתין'}
                                </span>
                              </td>
                              <td className="py-2 px-2.5 text-slate-500">
                                {pc.failure_reason || '—'}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Attendance Records: Mobile Cards + Desktop Table */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-4 sm:p-5 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <div>
                    <h3 className="text-base font-bold text-ariel-navy">
                      רשימת סטודנטים ונוכחות ({staffBundle.records.length})
                    </h3>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {selectedRoundFilterId === 'ALL'
                        ? 'תצוגה מצטברת לכל הסבבים במפגש זה. בחר סבב ספציפי לבדיקת תוצאותיו בנפרד.'
                        : (() => {
                            const r = staffBundle.session?.rounds.find((rd) => rd.id === selectedRoundFilterId);
                            return r
                              ? `סבב ${r.round_number} (${MODE_LABELS_HE[r.verification_mode]}) — ${
                                  r.is_active ? 'פעיל כעת' : 'סגור'
                                }`
                              : '';
                          })()}
                    </p>
                  </div>

                  {/* Per-Round Inspection Filter */}
                  {staffBundle.session && staffBundle.session.rounds.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setSelectedRoundFilterId('ALL')}
                        className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors ${
                          selectedRoundFilterId === 'ALL'
                            ? 'bg-ariel-navy text-white border-ariel-navy'
                            : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                        }`}
                      >
                        סיכום מפגש
                      </button>
                      {staffBundle.session.rounds.map((rnd) => (
                        <button
                          key={rnd.id}
                          type="button"
                          onClick={() => setSelectedRoundFilterId(rnd.id)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors inline-flex items-center gap-1.5 ${
                            selectedRoundFilterId === rnd.id
                              ? 'bg-ariel-accent text-white border-ariel-accent'
                              : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                          }`}
                        >
                          סבב {rnd.round_number}
                          {rnd.is_active && (
                            <span
                              className={`w-1.5 h-1.5 rounded-full ${
                                selectedRoundFilterId === rnd.id ? 'bg-white' : 'bg-emerald-500'
                              }`}
                            />
                          )}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {/* Mobile Card List (no horizontal overflow on 360px/390px) */}
                <div className="md:hidden space-y-3">
                  {staffBundle.records.map((rec) => {
                    const selectedRoundResult =
                      selectedRoundFilterId === 'ALL'
                        ? null
                        : rec.round_results.find((rr) => rr.round_id === selectedRoundFilterId) || null;
                    const badge =
                      selectedRoundFilterId === 'ALL'
                        ? STATUS_LABELS_HE[rec.status]
                        : selectedRoundResult
                        ? ROUND_STATUS_LABELS_HE[selectedRoundResult.status] || ROUND_STATUS_LABELS_HE.PENDING
                        : { label: 'טרם אומת בסבב', cls: 'bg-slate-100 text-slate-600 border-slate-200' };
                    return (
                      <div
                        key={rec.id}
                        className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/50 space-y-2.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-bold text-sm text-slate-900 truncate">
                              {rec.student_name || 'סטודנט'}
                            </div>
                            <div className="text-xs text-slate-500 truncate">
                              <bdi>{rec.university_id || rec.student_email}</bdi>
                            </div>
                          </div>
                          <span
                            className={`inline-flex flex-shrink-0 px-2.5 py-0.5 rounded-full text-xs font-bold border ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                        </div>

                        {selectedRoundFilterId === 'ALL' ? (
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 pt-1 border-t border-slate-200/70">
                            <div>
                              <span className="text-slate-400">כניסה/יציאה: </span>
                              {rec.entry_at ? (
                                <bdi>{new Date(rec.entry_at).toLocaleTimeString('he-IL')}</bdi>
                              ) : (
                                '—'
                              )}
                              {' / '}
                              {rec.exit_at ? (
                                <bdi>{new Date(rec.exit_at).toLocaleTimeString('he-IL')}</bdi>
                              ) : (
                                '—'
                              )}
                            </div>
                            <div>
                              <span className="text-slate-400">סבבים: </span>
                              <strong>
                                {rec.round_results.filter((r) => r.status === 'PRESENT').length} /{' '}
                                {staffBundle.session?.rounds.length || 0}
                              </strong>
                            </div>
                          </div>
                        ) : (
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 pt-1 border-t border-slate-200/70">
                            <div>
                              <span className="text-slate-400">שיטה: </span>
                              {selectedRoundResult?.method_used
                                ? METHOD_LABELS_HE[selectedRoundResult.method_used] || selectedRoundResult.method_used
                                : '—'}
                            </div>
                            <div>
                              <span className="text-slate-400">אומת ב: </span>
                              {selectedRoundResult?.verified_at ? (
                                <bdi>{new Date(selectedRoundResult.verified_at).toLocaleTimeString('he-IL')}</bdi>
                              ) : (
                                '—'
                              )}
                            </div>
                          </div>
                        )}

                        <button
                          onClick={() => {
                            setEditingRecord(rec);
                            setOverrideStatus(rec.status);
                            setOverrideReason('');
                          }}
                          className="w-full min-h-[44px] px-3 py-2 text-xs font-semibold text-ariel-navy bg-white border border-slate-200 hover:bg-slate-100 rounded-xl inline-flex items-center justify-center gap-1.5"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          ערוך / תיקון ידני
                        </button>
                      </div>
                    );
                  })}
                </div>

                {/* Desktop Table */}
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-sm text-right">
                    <thead className="text-xs text-slate-500 border-b border-slate-200">
                      <tr>
                        <th className="py-2.5 px-3">סטודנט</th>
                        <th className="py-2.5 px-3">
                          {selectedRoundFilterId === 'ALL' ? 'סטטוס מצטבר' : 'סטטוס בסבב'}
                        </th>
                        <th className="py-2.5 px-3">
                          {selectedRoundFilterId === 'ALL' ? 'כניסה / יציאה' : 'שיטת אימות / מיקום'}
                        </th>
                        <th className="py-2.5 px-3">
                          {selectedRoundFilterId === 'ALL' ? 'סבבים' : 'זמן אימות'}
                        </th>
                        <th className="py-2.5 px-3">תיקון ידני</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {staffBundle.records.map((rec) => {
                        const selectedRoundResult =
                          selectedRoundFilterId === 'ALL'
                            ? null
                            : rec.round_results.find((rr) => rr.round_id === selectedRoundFilterId) || null;
                        const badge =
                          selectedRoundFilterId === 'ALL'
                            ? STATUS_LABELS_HE[rec.status]
                            : selectedRoundResult
                            ? ROUND_STATUS_LABELS_HE[selectedRoundResult.status] || ROUND_STATUS_LABELS_HE.PENDING
                            : { label: 'טרם אומת בסבב', cls: 'bg-slate-100 text-slate-600 border-slate-200' };
                        return (
                          <tr key={rec.id} className="hover:bg-slate-50/70">
                            <td className="py-3 px-3">
                              <div className="font-semibold text-slate-800">
                                {rec.student_name || 'סטודנט'}
                              </div>
                              <div className="text-xs text-slate-400">
                                <bdi>{rec.university_id || rec.student_email}</bdi>
                              </div>
                            </td>
                            <td className="py-3 px-3">
                              <span
                                className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-bold border ${badge.cls}`}
                              >
                                {badge.label}
                              </span>
                              {selectedRoundFilterId === 'ALL' && rec.audit_history.length > 0 && (
                                <span className="block text-[10px] text-slate-400 mt-1">
                                  {rec.audit_history.length} תיקוני ביקורת
                                </span>
                              )}
                            </td>
                            {selectedRoundFilterId === 'ALL' ? (
                              <>
                                <td className="py-3 px-3 text-xs text-slate-600">
                                  {rec.entry_at ? (
                                    <bdi>{new Date(rec.entry_at).toLocaleTimeString('he-IL')}</bdi>
                                  ) : (
                                    '—'
                                  )}
                                  {' / '}
                                  {rec.exit_at ? (
                                    <>
                                      <bdi>{new Date(rec.exit_at).toLocaleTimeString('he-IL')}</bdi>
                                      {rec.is_provisional_duration && (
                                        <span className="mr-1 px-1.5 py-0.5 bg-amber-50 text-amber-700 rounded text-[10px]">
                                          זמני
                                        </span>
                                      )}
                                    </>
                                  ) : (
                                    '—'
                                  )}
                                </td>
                                <td className="py-3 px-3 text-xs text-slate-600">
                                  {rec.round_results.filter((r) => r.status === 'PRESENT').length} /{' '}
                                  {staffBundle.session?.rounds.length || 0}
                                </td>
                              </>
                            ) : (
                              <>
                                <td className="py-3 px-3 text-xs text-slate-600">
                                  {selectedRoundResult?.method_used
                                    ? METHOD_LABELS_HE[selectedRoundResult.method_used] ||
                                      selectedRoundResult.method_used
                                    : selectedRoundResult?.location_status || '—'}
                                  {selectedRoundResult?.distance_meters != null && (
                                    <span className="mr-1.5 text-slate-400">
                                      (<bdi>{Math.round(selectedRoundResult.distance_meters)}m</bdi>)
                                    </span>
                                  )}
                                </td>
                                <td className="py-3 px-3 text-xs text-slate-600">
                                  {selectedRoundResult?.verified_at ? (
                                    <bdi>
                                      {new Date(selectedRoundResult.verified_at).toLocaleTimeString('he-IL')}
                                    </bdi>
                                  ) : (
                                    '—'
                                  )}
                                </td>
                              </>
                            )}
                            <td className="py-3 px-3">
                              <button
                                onClick={() => {
                                  setEditingRecord(rec);
                                  setOverrideStatus(rec.status);
                                  setOverrideReason('');
                                }}
                                className="px-2.5 py-1 text-xs font-semibold text-ariel-navy bg-slate-100 hover:bg-slate-200 rounded-lg inline-flex items-center gap-1"
                              >
                                <Edit3 className="w-3.5 h-3.5" />
                                ערוך
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* Override Dialog */}
      {editingRecord && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleOverrideSubmit}
            className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-md w-full p-6 space-y-4"
          >
            <h3 className="text-base font-bold text-ariel-navy">
              תיקון רשומת נוכחות — {editingRecord.student_name}
            </h3>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">סטטוס חדש</label>
              <select
                value={overrideStatus}
                onChange={(e) => setOverrideStatus(e.target.value as AttendanceStatus)}
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl bg-slate-50"
              >
                <option value="PRESENT">נוכח (PRESENT)</option>
                <option value="LATE">איחור (LATE)</option>
                <option value="EXCUSED">מאושר (EXCUSED)</option>
                <option value="INCONCLUSIVE">לא חד-משמעי (INCONCLUSIVE)</option>
                <option value="ABSENT">נעדר (ABSENT)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                סיבת התיקון (נשמרת ביומן הביקורת)
              </label>
              <textarea
                required
                minLength={3}
                rows={3}
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
                placeholder="לדוגמה: אישור רפואי או אימות מאוחר של המרצה..."
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingRecord(null)}
                className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl"
              >
                ביטול
              </button>
              <button
                type="submit"
                disabled={actionLoading || overrideReason.trim().length < 3}
                className="px-4 py-2 text-xs font-bold bg-ariel-navy text-white rounded-xl disabled:opacity-50"
              >
                שמור תיקון
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ────────────────── STUDENT VIEW (Mobile-First) ────────────────── */}
      {!loading && !permissionDeniedMsg && !isStaff && selectedLesson && studentStatus && (
        <div className="max-w-xl mx-auto space-y-5">
          {!studentStatus.session ? (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-8 text-center space-y-2">
              <Clock className="w-10 h-10 text-slate-400 mx-auto" />
              <h3 className="font-bold text-slate-800">מפגש הנוכחות טרם נפתח</h3>
              <p className="text-sm text-slate-500">
                המתן שהמרצה או המתרגל יפתחו את סבב הנוכחות ולחץ על רענון.
              </p>
            </div>
          ) : (
            <>
              {/* Current Round & Aggregate Session Summary */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    {studentStatus.session.status === 'OPEN' && studentStatus.active_round ? (
                      <>
                        <p className="text-xs text-slate-500">
                          סטטוס בסבב הנוכחי (סבב {studentStatus.active_round.round_number})
                        </p>
                        <p className="text-lg font-bold text-ariel-navy mt-0.5">
                          {studentStatus.current_round_result?.status === 'PRESENT'
                            ? 'נוכח — אומת בסבב זה'
                            : 'ממתין לאימות בסבב זה'}
                        </p>
                      </>
                    ) : (
                      <>
                        <p className="text-xs text-slate-500">הסטטוס המצטבר שלך במפגש</p>
                        <p className="text-lg font-bold text-ariel-navy mt-0.5">
                          {studentStatus.record
                            ? STATUS_LABELS_HE[studentStatus.record.status].label
                            : 'טרם נרשמה נוכחות'}
                        </p>
                      </>
                    )}
                    {studentStatus.record && studentStatus.session.status === 'OPEN' && studentStatus.active_round && (
                      <p className="text-xs text-slate-500 mt-1">
                        סטטוס מצטבר במפגש:{' '}
                        <strong className="text-slate-700">
                          {STATUS_LABELS_HE[studentStatus.record.status].label}
                        </strong>
                        {' · '}
                        סבבים שאומתו:{' '}
                        <strong>
                          {studentStatus.record.round_results.filter((r) => r.status === 'PRESENT').length} /{' '}
                          {studentStatus.session.rounds.length}
                        </strong>
                      </p>
                    )}
                    {studentStatus.record?.is_provisional_duration && (
                      <p className="text-[11px] text-amber-700 mt-1">
                        זמן היציאה משוער לפי הבדיקה האחרונה (זמני)
                      </p>
                    )}
                  </div>
                  <UserCheck
                    className={`w-8 h-8 flex-shrink-0 ${
                      studentStatus.active_round
                        ? studentStatus.current_round_result?.status === 'PRESENT'
                          ? 'text-emerald-600'
                          : 'text-amber-500'
                        : 'text-emerald-600'
                    }`}
                  />
                </div>

                {/* Per-round historical badges */}
                {studentStatus.session.rounds.length > 0 && studentStatus.record && (
                  <div className="pt-2.5 border-t border-slate-100 flex flex-wrap gap-2">
                    {studentStatus.session.rounds.map((rnd) => {
                      const rr = studentStatus.record!.round_results.find((r) => r.round_id === rnd.id);
                      const isPresent = rr?.status === 'PRESENT';
                      return (
                        <span
                          key={rnd.id}
                          className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold border ${
                            isPresent
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : rnd.is_active
                              ? 'bg-amber-50 text-amber-800 border-amber-200'
                              : 'bg-slate-50 text-slate-500 border-slate-200'
                          }`}
                        >
                          סבב {rnd.round_number}: {isPresent ? 'אומת ✓' : rnd.is_active ? 'ממתין' : 'לא אומת'}
                        </span>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Active Round Already Verified Confirmation */}
              {studentStatus.session.status === 'OPEN' &&
                studentStatus.active_round &&
                studentStatus.current_round_result?.status === 'PRESENT' && (
                  <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-5 flex items-center gap-3 text-emerald-900">
                    <CheckCircle2 className="w-6 h-6 text-emerald-600 flex-shrink-0" />
                    <div>
                      <p className="text-sm font-bold">
                        נוכחותך אומתה בהצלחה עבור סבב {studentStatus.active_round.round_number}
                      </p>
                      <p className="text-xs text-emerald-800 mt-0.5">
                        {studentStatus.current_round_result.method_used
                          ? `שיטת אימות: ${
                              METHOD_LABELS_HE[studentStatus.current_round_result.method_used] ||
                              studentStatus.current_round_result.method_used
                            }`
                          : 'האימות נרשם במערכת.'}
                      </p>
                    </div>
                  </div>
                )}

              {/* Active Round Check-In */}
              {studentStatus.session.status === 'OPEN' &&
                studentStatus.active_round &&
                studentStatus.current_round_result?.status !== 'PRESENT' && (() => {
                  const serverFallbackAuthorized =
                    studentStatus.current_round_result?.location_status === 'FALLBACK_SHARED_QR' ||
                    studentStatus.current_round_result?.location_status === 'REJECTED_DISTANCE' ||
                    studentStatus.current_round_result?.location_status === 'UNAVAILABLE';
                  const showSharedQrFallback =
                    locationResult?.next_step === 'SHARED_QR' || serverFallbackAuthorized;
                  return (
                  <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-5">
                    <div className="flex items-center justify-between">
                      <h3 className="font-bold text-ariel-navy">
                        סבב {studentStatus.active_round.round_number} פתוח לרישום
                      </h3>
                      <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 font-bold">
                        {studentStatus.active_round.verification_mode === 'QR_ONLY'
                          ? 'QR בלבד (ללא GPS)'
                          : studentStatus.active_round.verification_mode === 'SHARED_QR_FIRST'
                          ? 'QR משותף (לגאסי)'
                          : 'GPS + QR אישי'}
                      </span>
                    </div>

                    {/* Step 1: Location -> Step 2: Personal QR (in DEFAULT mode) */}
                    {studentStatus.active_round.verification_mode === 'DEFAULT' && (
                      <div className="space-y-4">
                        {!locationResult ||
                        locationResult.location_status === 'RETRY_NEEDED' ? (
                          <div className="space-y-3">
                            {locationResult?.message_he && (
                              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                                {locationResult.message_he}
                              </div>
                            )}
                            {!locationResult && serverFallbackAuthorized && (
                              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                                אימות המיקום בסבב זה הועבר למסלול גיבוי — ניתן לסרוק את ה-QR המשותף למטה או לנסות אימות מיקום שוב.
                              </div>
                            )}
                            <button
                              onClick={handleVerifyLocation}
                              disabled={actionLoading}
                              className="w-full py-3.5 px-4 bg-ariel-navy hover:bg-slate-800 text-white font-bold rounded-xl flex items-center justify-center gap-2 text-sm"
                            >
                              {actionLoading ? (
                                <Loader2 className="w-4 h-4 animate-spin" />
                              ) : (
                                <MapPin className="w-4 h-4" />
                              )}
                              אמת מיקום כעת (שלב 1)
                            </button>
                          </div>
                        ) : locationResult.location_status === 'APPROVED' &&
                          locationResult.personal_qr_token ? (
                          <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 space-y-3 text-center">
                            <p className="text-xs font-bold text-emerald-800">
                              {locationResult.message_he}
                            </p>
                            <QrMatrixDisplay
                              value={locationResult.personal_qr_token}
                              size={160}
                              label="QR אישי חד-פעמי (ללא מצלמה)"
                            />
                            <button
                              onClick={handleRedeemPersonalQr}
                              disabled={actionLoading}
                              className="w-full py-3 px-4 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl text-sm"
                            >
                              {actionLoading ? 'מאמת...' : 'פוענח בדפדפן — אשר QR אישי'}
                            </button>
                          </div>
                        ) : (
                          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                            {locationResult.message_he}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Shared QR Scanner / Fallback */}
                    {(studentStatus.active_round.verification_mode === 'QR_ONLY' ||
                      studentStatus.active_round.verification_mode === 'SHARED_QR_FIRST' ||
                      showSharedQrFallback) && (
                      <form onSubmit={handleRedeemSharedQr} className="space-y-3 pt-2 border-t border-slate-100">
                        <p className="text-xs font-bold text-slate-700">
                          סריקת QR משותף המוקרן בכיתה
                        </p>
                        {/* video is always in DOM so videoRef is never null when we attach stream */}
                        <video
                          ref={videoRef}
                          className={`w-full rounded-xl border border-slate-200 max-h-52 object-cover${cameraActive ? '' : ' hidden'}`}
                          muted
                          playsInline
                        />
                        {!cameraActive ? (
                          <button
                            type="button"
                            onClick={handleStartCameraScanner}
                            className="w-full py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold rounded-xl flex items-center justify-center gap-2 text-xs"
                          >
                            <Camera className="w-4 h-4" />
                            פתח מצלמה לסריקת QR
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={stopCamera}
                            className="text-xs text-rose-600 font-semibold"
                          >
                            סגור מצלמה
                          </button>
                        )}
                        {cameraError && <p className="text-xs text-amber-700">{cameraError}</p>}
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={sharedQrInput}
                            onChange={(e) => setSharedQrInput(e.target.value)}
                            placeholder="הזן או הדבק קוד אתגר (SQR_...)"
                            dir="ltr"
                            className="flex-1 px-3 py-2 text-sm border border-slate-200 rounded-xl"
                          />
                          <button
                            type="submit"
                            disabled={actionLoading || !sharedQrInput.trim()}
                            className="px-4 py-2 bg-emerald-600 text-white text-xs font-bold rounded-xl disabled:opacity-50"
                          >
                            אמת קוד
                          </button>
                        </div>
                      </form>
                    )}
                  </div>
                  );
                })()}

              {/* Background Presence Checks Info */}
              {studentStatus.record?.status === 'PRESENT' && (
                <div className="bg-blue-50/70 border border-blue-200 rounded-2xl p-4 space-y-2 text-xs text-blue-900">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold flex items-center gap-1.5">
                      <Info className="w-4 h-4 text-blue-600" />
                      {studentStatus.session.presence_checks_enabled === false
                        ? 'בדיקות נוכחות תקופתיות מושבתות כעת'
                        : studentStatus.session.presence_demo_mode
                        ? 'בדיקות נוכחות תקופתיות ברקע (מצב בדיקת דמו: כל 60 שניות)'
                        : `בדיקות נוכחות תקופתיות ברקע (כל ${Math.round(
                            (studentStatus.session.presence_interval_min_seconds || 300) / 60
                          )}–${Math.round(
                            (studentStatus.session.presence_interval_max_seconds || 900) / 60
                          )} דקות)`}
                    </span>
                    {studentStatus.session.status === 'OPEN' && (
                      <button
                        onClick={handleManualPresencePing}
                        disabled={actionLoading}
                        className="px-2.5 py-1 bg-white border border-blue-200 rounded-lg font-bold text-blue-800 hover:bg-blue-100"
                      >
                        בדוק כעת
                      </button>
                    )}
                  </div>
                  <p className="text-blue-800">
                    אין צורך בפעולה מצדך. שים לב: מעבר לטאב אחר, נעילת מסך או ניתוק רשת עלולים להגביל
                    בדיקות דפדפן ברקע — במקרה כזה הבדיקה תירשם כ&quot;לא חד-משמעית&quot; (Inconclusive)
                    ולעולם לא כהיעדרות אוטומטית.
                  </p>
                  {presenceNote && <p className="font-semibold text-blue-950">{presenceNote}</p>}
                </div>
              )}

              {/* Manual Request Form (only while session is OPEN) */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
                <h3 className="text-sm font-bold text-ariel-navy">בקשת אימות ידני מהמרצה/מתרגל</h3>
                {studentStatus.session.status === 'OPEN' ? (
                  <form onSubmit={handleSubmitManualRequest} className="space-y-3">
                    <textarea
                      rows={2}
                      value={manualReason}
                      onChange={(e) => setManualReason(e.target.value)}
                      placeholder="הסבר קצר (למשל: בעיית GPS בכיתה או מצלמה לא זמינה)..."
                      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl"
                    />
                    <button
                      type="submit"
                      disabled={actionLoading || manualReason.trim().length < 3}
                      className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-xl inline-flex items-center gap-1.5 disabled:opacity-50"
                    >
                      <Send className="w-3.5 h-3.5" />
                      שלח בקשה ידנית
                    </button>
                  </form>
                ) : (
                  <p className="text-xs text-slate-500">
                    מפגש הנוכחות נסגר — לא ניתן להגיש בקשות ידניות חדשות. בקשות שהוגשו לפני הסגירה
                    עדיין זמינות לבדיקת הסגל.
                  </p>
                )}

                {studentStatus.manual_requests.length > 0 && (
                  <div className="pt-3 border-t border-slate-100 space-y-2">
                    {studentStatus.manual_requests.map((mr) => (
                      <div
                        key={mr.id}
                        className="flex items-center justify-between text-xs bg-slate-50 p-2.5 rounded-lg"
                      >
                        <span className="text-slate-700">{mr.reason}</span>
                        <span className="font-bold text-slate-600">{mr.status}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};
