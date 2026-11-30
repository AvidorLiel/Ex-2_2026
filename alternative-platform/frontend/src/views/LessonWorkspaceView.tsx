import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  BookOpen,
  Calendar,
  CheckCircle2,
  Clock,
  LayoutGrid,
  Loader2,
  MapPin,
  MessageSquare,
  QrCode,
  Settings,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  Course,
  Lesson,
  LessonStatus,
  LessonWorkspaceTab,
  NavigationSection,
  User,
} from '../types';
import { api, ApiError } from '../services/api';
import { AttendanceView } from './AttendanceView';
import { PollsView } from './PollsView';
import { QuestionsView } from './QuestionsView';
import { AiInsightsView } from './AiInsightsView';

interface LessonWorkspaceViewProps {
  currentUser: User;
  course: Course;
  lesson: Lesson;
  courseLessons: Lesson[];
  activeTab: LessonWorkspaceTab;
  onSelectTab: (tab: LessonWorkspaceTab) => void;
  onSelectLesson: (lessonId: string) => void;
  onBackToCourse: () => void;
  onNavigate: (section: NavigationSection) => void;
  onRefreshAcademicData: () => Promise<void>;
}

const LESSON_STATUS_META: Record<LessonStatus, { label: string; cls: string }> = {
  ACTIVE: { label: 'פעיל כעת', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  SCHEDULED: { label: 'מתוכנן', cls: 'bg-blue-50 text-blue-700 border-blue-200' },
  COMPLETED: { label: 'הושלם', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
  CANCELLED: { label: 'בוטל', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
};

export const LessonWorkspaceView: React.FC<LessonWorkspaceViewProps> = ({
  currentUser,
  course,
  lesson,
  courseLessons,
  activeTab,
  onSelectTab,
  onSelectLesson,
  onBackToCourse,
  onNavigate,
  onRefreshAcademicData,
}) => {
  const role = currentUser.active_role;
  const isStaff = ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'].includes(role);
  const isCourseManager = ['project_owner', 'administrator', 'lecturer'].includes(role);

  const [verifiedLesson, setVerifiedLesson] = useState<Lesson>(lesson);
  const [verifying, setVerifying] = useState(false);
  const [accessError, setAccessError] = useState<string | null>(null);

  // Settings form state
  const [statusVal, setStatusVal] = useState<LessonStatus>(lesson.status);
  const [radiusVal, setRadiusVal] = useState<number>(lesson.allowed_radius_meters);
  const [attEnabled, setAttEnabled] = useState<boolean>(lesson.attendance_enabled);
  const [pollsEnabled, setPollsEnabled] = useState<boolean>(lesson.polls_enabled);
  const [commentsEnabled, setCommentsEnabled] = useState<boolean>(lesson.comments_enabled);
  const [aiEnabled, setAiEnabled] = useState<boolean>(lesson.ai_summary_enabled);
  const [savingSettings, setSavingSettings] = useState(false);
  const [settingsMsg, setSettingsMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    setVerifiedLesson(lesson);
    setStatusVal(lesson.status);
    setRadiusVal(lesson.allowed_radius_meters);
    setAttEnabled(lesson.attendance_enabled);
    setPollsEnabled(lesson.polls_enabled);
    setCommentsEnabled(lesson.comments_enabled);
    setAiEnabled(lesson.ai_summary_enabled);
    setSettingsMsg(null);
  }, [lesson]);

  // Verify server-side access for this specific lesson
  useEffect(() => {
    let cancelled = false;
    setVerifying(true);
    setAccessError(null);
    api
      .getLessonDetail(course.id, lesson.id)
      .then((detail) => {
        if (!cancelled) setVerifiedLesson(detail);
      })
      .catch((err: any) => {
        if (!cancelled) {
          setAccessError(
            err instanceof ApiError
              ? err.message
              : 'אין לך הרשאה לצפות בשיעור זה'
          );
        }
      })
      .finally(() => {
        if (!cancelled) setVerifying(false);
      });
    return () => {
      cancelled = true;
    };
  }, [course.id, lesson.id]);

  const availableTabs = useMemo(() => {
    const tabs: { id: LessonWorkspaceTab; label: string; icon: React.ReactNode }[] = [
      { id: 'overview', label: 'סקירת שיעור', icon: <LayoutGrid className="w-4 h-4" /> },
    ];
    if (verifiedLesson.attendance_enabled) {
      tabs.push({ id: 'attendance', label: 'נוכחות', icon: <QrCode className="w-4 h-4" /> });
    }
    if (verifiedLesson.polls_enabled) {
      tabs.push({ id: 'polls', label: 'סקרים', icon: <BarChart3 className="w-4 h-4" /> });
    }
    if (verifiedLesson.comments_enabled) {
      tabs.push({ id: 'questions', label: 'שאלות והערות', icon: <MessageSquare className="w-4 h-4" /> });
    }
    if (isStaff && verifiedLesson.ai_summary_enabled) {
      tabs.push({ id: 'ai_insights', label: 'תובנות AI', icon: <Sparkles className="w-4 h-4" /> });
    }
    if (isCourseManager) {
      tabs.push({ id: 'settings', label: 'הגדרות שיעור', icon: <Settings className="w-4 h-4" /> });
    }
    return tabs;
  }, [verifiedLesson, isStaff, isCourseManager]);

  // Ensure activeTab is always valid for current role and feature flags
  const effectiveTab: LessonWorkspaceTab = availableTabs.some((t) => t.id === activeTab)
    ? activeTab
    : 'overview';

  useEffect(() => {
    if (effectiveTab !== activeTab) {
      onSelectTab(effectiveTab);
    }
  }, [effectiveTab, activeTab, onSelectTab]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingSettings(true);
    setSettingsMsg(null);
    try {
      const updated = await api.updateLesson(course.id, verifiedLesson.id, {
        status: statusVal,
        allowed_radius_meters: radiusVal,
        attendance_enabled: attEnabled,
        polls_enabled: pollsEnabled,
        comments_enabled: commentsEnabled,
        ai_summary_enabled: aiEnabled,
      });
      setVerifiedLesson(updated);
      setSettingsMsg({ type: 'ok', text: 'הגדרות השיעור נשמרו בהצלחה.' });
      await onRefreshAcademicData();
    } catch (err: any) {
      setSettingsMsg({
        type: 'err',
        text: err instanceof ApiError ? err.message : 'שגיאה בשמירת הגדרות השיעור',
      });
    } finally {
      setSavingSettings(false);
    }
  };

  if (accessError) {
    return (
      <div className="bg-white rounded-2xl border border-amber-200 p-10 text-center space-y-3 max-w-lg mx-auto">
        <ShieldAlert className="w-10 h-10 text-amber-600 mx-auto" />
        <h2 className="text-base font-bold text-slate-900">הגישה לשיעור זה נדחתה</h2>
        <p className="text-sm text-slate-600">{accessError}</p>
        <button
          onClick={onBackToCourse}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-ariel-navy text-white text-xs font-bold hover:bg-slate-800"
        >
          <ArrowRight className="w-3.5 h-3.5" />
          חזרה לסביבת הקורס
        </button>
      </div>
    );
  }

  const statusMeta = LESSON_STATUS_META[verifiedLesson.status];

  return (
    <div className="space-y-5 animate-fade-in">
      {/* Breadcrumb Bar */}
      <nav aria-label="ניווט מיקום" className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[11px] sm:text-xs text-slate-500">
        <button
          onClick={() => onNavigate('courses')}
          className="hover:text-ariel-navy transition-colors font-medium whitespace-nowrap"
        >
          הקורסים שלי
        </button>
        <span>/</span>
        <button
          onClick={onBackToCourse}
          className="hover:text-ariel-navy transition-colors font-medium inline-flex items-center gap-1 max-w-[190px] sm:max-w-none truncate"
        >
          <BookOpen className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
          <span className="truncate"><bdi>{course.code}</bdi> — {course.name}</span>
        </button>
        <span>/</span>
        <span className="text-slate-900 font-semibold truncate max-w-[200px] sm:max-w-[300px]">
          {verifiedLesson.title}
        </span>
      </nav>

      {/* Persistent Lesson Header + Navigation */}
      <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm overflow-hidden">
        <div className="p-4 sm:p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 border-b border-slate-100">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[11px] font-semibold">
                {verifiedLesson.lesson_type === 'TUTORIAL' ? 'תרגול' : 'הרצאה'}
              </span>
              <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${statusMeta.cls}`}>
                {statusMeta.label}
              </span>
              {verifying && <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-400" />}
            </div>
            <h1 className="text-lg sm:text-xl font-bold font-display text-slate-900 leading-snug break-words">
              {verifiedLesson.title}
            </h1>
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-slate-400" />
                <bdi>
                  {new Date(verifiedLesson.scheduled_start_time).toLocaleDateString('he-IL', {
                    weekday: 'short',
                    day: 'numeric',
                    month: 'short',
                  })}
                </bdi>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-slate-400" />
                <bdi>
                  {new Date(verifiedLesson.scheduled_start_time).toLocaleTimeString('he-IL', {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                  {' – '}
                  {new Date(verifiedLesson.scheduled_end_time).toLocaleTimeString('he-IL', {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </bdi>
              </span>
              {verifiedLesson.room && (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-slate-400" />
                  חדר <bdi>{verifiedLesson.room}</bdi>
                </span>
              )}
            </div>
          </div>

          {/* Quick Lesson Switcher & Back */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 flex-shrink-0 w-full lg:w-auto">
            {courseLessons.length > 1 && (
              <select
                aria-label="החלף שיעור בקורס"
                value={verifiedLesson.id}
                onChange={(e) => onSelectLesson(e.target.value)}
                className="w-full sm:w-auto sm:max-w-[240px] px-3 py-2 min-h-[44px] sm:min-h-0 text-xs font-medium bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-ariel-accent"
              >
                {courseLessons.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.title} ({l.lesson_type === 'TUTORIAL' ? 'תרגול' : 'הרצאה'})
                  </option>
                ))}
              </select>
            )}
            <button
              onClick={onBackToCourse}
              className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-3.5 py-2 min-h-[44px] sm:min-h-0 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 transition-colors whitespace-nowrap"
            >
              <ArrowRight className="w-3.5 h-3.5" />
              חזרה לקורס
            </button>
          </div>
        </div>

        {/* Persistent Lesson Tab Strip (2-col mobile grid so all tabs stay accessible, single-row flex on desktop) */}
        <div
          role="tablist"
          aria-label="מודולי שיעור"
          className="p-2 sm:px-6 sm:py-0 grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-1 bg-slate-50/60"
        >
          {availableTabs.map((tab) => {
            const active = effectiveTab === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={active}
                onClick={() => onSelectTab(tab.id)}
                className={`inline-flex items-center justify-center sm:justify-start gap-2 px-3 py-2.5 sm:py-3 min-h-[44px] text-xs font-semibold rounded-xl sm:rounded-none sm:border-b-2 transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-white sm:bg-white/70 text-ariel-navy shadow-sm sm:shadow-none sm:border-ariel-navy'
                    : 'text-slate-500 hover:text-slate-800 hover:bg-white/50 sm:border-transparent'
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* ── Overview Tab ──────────────────────────────────────────────── */}
      {effectiveTab === 'overview' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {verifiedLesson.attendance_enabled && (
              <button
                onClick={() => onSelectTab('attendance')}
                className="text-right bg-white rounded-2xl border border-slate-200/90 hover:border-emerald-300 p-5 transition-colors group"
              >
                <div className="flex items-center justify-between">
                  <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
                    <QrCode className="w-5 h-5" />
                  </div>
                  <span className="text-xs font-semibold text-emerald-700 group-hover:translate-x-[-2px] transition-transform">
                    פתח ←
                  </span>
                </div>
                <h3 className="text-sm font-bold text-slate-900 mt-3">נוכחות חכמה</h3>
                <p className="text-xs text-slate-500 mt-1">
                  {isStaff
                    ? 'ניהול סבבי נוכחות, הקרנת QR משותף (~500ms) ואישור בקשות.'
                    : 'רישום נוכחות באמצעות QR בלבד או GPS + QR.'}
                </p>
              </button>
            )}

            {verifiedLesson.polls_enabled && (
              <button
                onClick={() => onSelectTab('polls')}
                className="text-right bg-white rounded-2xl border border-slate-200/90 hover:border-indigo-300 p-5 transition-colors group"
              >
                <div className="flex items-center justify-between">
                  <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center">
                    <BarChart3 className="w-5 h-5" />
                  </div>
                  <span className="text-xs font-semibold text-indigo-700 group-hover:translate-x-[-2px] transition-transform">
                    פתח ←
                  </span>
                </div>
                <h3 className="text-sm font-bold text-slate-900 mt-3">סקרי זמן-אמת</h3>
                <p className="text-xs text-slate-500 mt-1">
                  {isStaff
                    ? 'הפעלת סקרים אינטראקטיביים ומעקב תוצאות בזמן אמת.'
                    : 'מענה לסקרים הפעילים בשיעור וצפייה בתוצאות.'}
                </p>
              </button>
            )}

            {verifiedLesson.comments_enabled && (
              <button
                onClick={() => onSelectTab('questions')}
                className="text-right bg-white rounded-2xl border border-slate-200/90 hover:border-blue-300 p-5 transition-colors group"
              >
                <div className="flex items-center justify-between">
                  <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center">
                    <MessageSquare className="w-5 h-5" />
                  </div>
                  <span className="text-xs font-semibold text-blue-700 group-hover:translate-x-[-2px] transition-transform">
                    פתח ←
                  </span>
                </div>
                <h3 className="text-sm font-bold text-slate-900 mt-3">שאלות והערות</h3>
                <p className="text-xs text-slate-500 mt-1">
                  {isStaff
                    ? 'מענה ציבורי או פרטי לשאלות, מחשבות והצעות מהכיתה.'
                    : 'שליחת שאלות, הערות והצעות לסגל הקורס.'}
                </p>
              </button>
            )}
          </div>

          {/* Compact Lesson Metadata Summary */}
          <div className="bg-white rounded-2xl border border-slate-200/90 p-5 flex flex-wrap items-center justify-between gap-4 text-xs text-slate-600">
            <div className="flex flex-wrap items-center gap-3">
              <span>
                קורס: <strong className="text-slate-900"><bdi>{course.code}</bdi></strong> — {course.name}
              </span>
              <span className="text-slate-300">|</span>
              <span>
                רדיוס נוכחות מוגדר: <strong className="text-slate-900"><bdi>{verifiedLesson.allowed_radius_meters}m</bdi></strong>
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`px-2 py-0.5 rounded-md font-medium ${verifiedLesson.attendance_enabled ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-400'}`}>
                נוכחות {verifiedLesson.attendance_enabled ? 'פעילה' : 'כבויה'}
              </span>
              <span className={`px-2 py-0.5 rounded-md font-medium ${verifiedLesson.polls_enabled ? 'bg-indigo-50 text-indigo-700' : 'bg-slate-100 text-slate-400'}`}>
                סקרים {verifiedLesson.polls_enabled ? 'פעילים' : 'כבויים'}
              </span>
              <span className={`px-2 py-0.5 rounded-md font-medium ${verifiedLesson.comments_enabled ? 'bg-blue-50 text-blue-700' : 'bg-slate-100 text-slate-400'}`}>
                שאלות {verifiedLesson.comments_enabled ? 'פעילות' : 'כבויות'}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* ── Attendance Tab (Locked to this lesson) ────────────────────── */}
      {effectiveTab === 'attendance' && verifiedLesson.attendance_enabled && (
        <AttendanceView
          currentUser={currentUser}
          courses={[course]}
          lessons={courseLessons}
          onNavigate={onNavigate}
          embedded
          lockedLessonId={verifiedLesson.id}
        />
      )}

      {/* ── Polls Tab (Locked to this lesson) ─────────────────────────── */}
      {effectiveTab === 'polls' && verifiedLesson.polls_enabled && (
        <PollsView
          currentUser={currentUser}
          courses={[course]}
          lessons={courseLessons}
          onNavigate={onNavigate}
          embedded
          lockedLessonId={verifiedLesson.id}
        />
      )}

      {/* ── Questions Tab (Locked to this lesson) ─────────────────────── */}
      {effectiveTab === 'questions' && verifiedLesson.comments_enabled && (
        <QuestionsView
          currentUser={currentUser}
          courses={[course]}
          lessons={courseLessons}
          onNavigate={onNavigate}
          embedded
          lockedLessonId={verifiedLesson.id}
        />
      )}

      {/* ── AI Insights Tab (Staff + Feature Flag) ────────────────────── */}
      {effectiveTab === 'ai_insights' && isStaff && verifiedLesson.ai_summary_enabled && (
        <AiInsightsView onNavigate={onNavigate} embedded />
      )}

      {/* ── Lesson Settings Tab (Course Managers Only) ────────────────── */}
      {effectiveTab === 'settings' && isCourseManager && (
        <form
          onSubmit={handleSaveSettings}
          className="bg-white rounded-2xl border border-slate-200/90 p-6 space-y-5 max-w-2xl"
        >
          <div>
            <h2 className="text-base font-bold text-slate-900">הגדרות ומודולי שיעור</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              שינויים כאן משפיעים מיידית על זמינות המודולים לסטודנטים ולמתרגלים בשיעור זה.
            </p>
          </div>

          {settingsMsg && (
            <div
              className={`p-3 rounded-xl border text-xs flex items-center gap-2 ${
                settingsMsg.type === 'ok'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-rose-50 border-rose-200 text-rose-800'
              }`}
            >
              {settingsMsg.type === 'ok' ? (
                <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
              ) : (
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
              )}
              <span>{settingsMsg.text}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">סטטוס שיעור</label>
              <select
                value={statusVal}
                onChange={(e) => setStatusVal(e.target.value as LessonStatus)}
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl bg-slate-50"
              >
                <option value="SCHEDULED">מתוכנן</option>
                <option value="ACTIVE">פעיל כעת</option>
                <option value="COMPLETED">הושלם</option>
                <option value="CANCELLED">בוטל</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                רדיוס נוכחות מותר (מטרים)
              </label>
              <input
                type="number"
                min={1}
                max={500}
                value={radiusVal}
                onChange={(e) => setRadiusVal(Number(e.target.value))}
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-xl bg-slate-50"
              />
            </div>
          </div>

          <div className="space-y-2.5 pt-2 border-t border-slate-100">
            <label className="flex items-center justify-between p-3 rounded-xl bg-slate-50/80 border border-slate-200/70 cursor-pointer">
              <span className="text-xs font-semibold text-slate-800">מודול נוכחות חכמה</span>
              <input
                type="checkbox"
                checked={attEnabled}
                onChange={(e) => setAttEnabled(e.target.checked)}
                className="rounded text-ariel-navy"
              />
            </label>
            <label className="flex items-center justify-between p-3 rounded-xl bg-slate-50/80 border border-slate-200/70 cursor-pointer">
              <span className="text-xs font-semibold text-slate-800">סקרי זמן-אמת</span>
              <input
                type="checkbox"
                checked={pollsEnabled}
                onChange={(e) => setPollsEnabled(e.target.checked)}
                className="rounded text-ariel-navy"
              />
            </label>
            <label className="flex items-center justify-between p-3 rounded-xl bg-slate-50/80 border border-slate-200/70 cursor-pointer">
              <span className="text-xs font-semibold text-slate-800">שאלות והערות</span>
              <input
                type="checkbox"
                checked={commentsEnabled}
                onChange={(e) => setCommentsEnabled(e.target.checked)}
                className="rounded text-ariel-navy"
              />
            </label>
            <label className="flex items-center justify-between p-3 rounded-xl bg-slate-50/80 border border-slate-200/70 cursor-pointer">
              <span className="text-xs font-semibold text-slate-800">תובנות AI (שלב 4)</span>
              <input
                type="checkbox"
                checked={aiEnabled}
                onChange={(e) => setAiEnabled(e.target.checked)}
                className="rounded text-ariel-navy"
              />
            </label>
          </div>

          <button
            type="submit"
            disabled={savingSettings}
            className="px-5 py-2.5 bg-ariel-navy hover:bg-slate-800 text-white text-xs font-bold rounded-xl transition-colors disabled:opacity-50"
          >
            {savingSettings ? 'שומר...' : 'שמור הגדרות שיעור'}
          </button>
        </form>
      )}
    </div>
  );
};
