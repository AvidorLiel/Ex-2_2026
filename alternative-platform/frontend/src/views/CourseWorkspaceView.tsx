import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  ArrowLeftRight,
  BarChart3,
  BookOpen,
  Calendar,
  CheckCircle2,
  AlertCircle,
  FileText,
  LayoutGrid,
  Loader2,
  MapPin,
  MessageSquare,
  QrCode,
  Settings,
  Sparkles,
  Users,
  X,
  Clock,
} from 'lucide-react';
import {
  Course,
  CourseStaffMember,
  CourseStudent,
  CourseWorkspaceTab,
  Lesson,
  LessonWorkspaceTab,
  NavigationSection,
  User,
} from '../types';
import { api, ApiError } from '../services/api';
import { AttendanceView } from './AttendanceView';
import { PollsView } from './PollsView';
import { QuestionsView } from './QuestionsView';
import { AiInsightsView } from './AiInsightsView';
import { HomeworkView } from './HomeworkView';
import { LessonCard } from '../components/LessonCard';

interface CourseWorkspaceViewProps {
  currentUser: User;
  courses: Course[];
  selectedCourse: Course;
  lessons: Lesson[];
  activeTab: CourseWorkspaceTab;
  selectedLessonId: string;
  onSelectCourse: (courseId: string) => void;
  onSelectTab: (tab: CourseWorkspaceTab) => void;
  onSelectLesson: (lessonId: string) => void;
  onOpenLesson?: (courseId: string, lessonId: string, tab?: LessonWorkspaceTab) => void;
  onNavigate: (section: NavigationSection) => void;
  onRefreshAcademicData: () => Promise<void>;
}

interface TabDef {
  id: CourseWorkspaceTab;
  label: string;
  icon: React.ReactNode;
  roles: 'all' | 'course_managers' | 'staff';
}

const WORKSPACE_TABS: TabDef[] = [
  { id: 'overview', label: 'סקירת קורס', icon: <LayoutGrid className="w-4 h-4" />, roles: 'all' },
  { id: 'lessons', label: 'שיעורים ומפגשים', icon: <Calendar className="w-4 h-4" />, roles: 'all' },
  { id: 'attendance', label: 'נוכחות', icon: <QrCode className="w-4 h-4" />, roles: 'all' },
  { id: 'polls', label: 'סקרים', icon: <BarChart3 className="w-4 h-4" />, roles: 'all' },
  { id: 'questions', label: 'שאלות והערות', icon: <MessageSquare className="w-4 h-4" />, roles: 'all' },
  { id: 'ai_insights', label: 'סיכומי AI ומשוב', icon: <Sparkles className="w-4 h-4" />, roles: 'course_managers' },
  { id: 'homework', label: 'מטלות והגשות', icon: <FileText className="w-4 h-4" />, roles: 'all' },
  { id: 'groups_staff', label: 'קבוצות תרגול וסגל', icon: <Users className="w-4 h-4" />, roles: 'all' },
  { id: 'settings', label: 'הגדרות קורס', icon: <Settings className="w-4 h-4" />, roles: 'course_managers' },
];

export const CourseWorkspaceView: React.FC<CourseWorkspaceViewProps> = ({
  currentUser,
  courses,
  selectedCourse,
  lessons,
  activeTab,
  selectedLessonId,
  onSelectCourse,
  onSelectTab,
  onSelectLesson,
  onOpenLesson,
  onNavigate,
  onRefreshAcademicData,
}) => {
  const role = currentUser.active_role;
  const isCourseManager = ['project_owner', 'administrator', 'lecturer'].includes(role);
  const isStaff = ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'].includes(role);

  const courseLessons = useMemo(
    () => lessons.filter((l) => l.course_id === selectedCourse.id),
    [lessons, selectedCourse.id]
  );

  const visibleTabs = useMemo(
    () =>
      WORKSPACE_TABS.filter((t) => {
        if (t.roles === 'all') return true;
        if (t.roles === 'course_managers') return isCourseManager;
        if (t.roles === 'staff') return isStaff;
        return false;
      }),
    [isCourseManager, isStaff]
  );

  const activeLesson = useMemo(
    () => courseLessons.find((l) => l.id === selectedLessonId) || null,
    [courseLessons, selectedLessonId]
  );

  const nextOrActiveLesson = useMemo(() => {
    const active = courseLessons.find((l) => l.status === 'ACTIVE');
    if (active) return active;
    const upcoming = courseLessons
      .filter((l) => l.status === 'SCHEDULED')
      .sort((a, b) => new Date(a.scheduled_start_time).getTime() - new Date(b.scheduled_start_time).getTime());
    return upcoming[0] || courseLessons[0] || null;
  }, [courseLessons]);

  // Staff & Roster state for Tutorial Groups & Staff tab
  const [staffMembers, setStaffMembers] = useState<CourseStaffMember[]>([]);
  const [students, setStudents] = useState<CourseStudent[]>([]);
  const [myGroupId, setMyGroupId] = useState<string | null>(null);
  const [loadingRoster, setLoadingRoster] = useState(false);
  const [rosterError, setRosterError] = useState<string | null>(null);

  // Transfer modal state
  const [transferTarget, setTransferTarget] = useState<{ groupId: string; groupName: string } | null>(null);
  const [transferStudentId, setTransferStudentId] = useState('');
  const [transferLoading, setTransferLoading] = useState(false);
  const [transferMsg, setTransferMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Course settings form state
  const [courseName, setCourseName] = useState(selectedCourse.name);
  const [courseDesc, setCourseDesc] = useState(selectedCourse.description || '');
  const [courseActive, setCourseActive] = useState(selectedCourse.is_active);
  const [savingSettings, setSavingSettings] = useState(false);
  const [settingsMsg, setSettingsMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [togglingLessonId, setTogglingLessonId] = useState<string | null>(null);

  useEffect(() => {
    setCourseName(selectedCourse.name);
    setCourseDesc(selectedCourse.description || '');
    setCourseActive(selectedCourse.is_active);
    setSettingsMsg(null);
  }, [selectedCourse]);

  const loadRosterData = useCallback(async () => {
    setLoadingRoster(true);
    setRosterError(null);
    try {
      const staff = await api.getCourseStaff(selectedCourse.id);
      setStaffMembers(staff);
      if (isStaff) {
        const stu = await api.getCourseStudents(selectedCourse.id);
        setStudents(stu);
        setMyGroupId(null);
      } else {
        setStudents([]);
        try {
          const myEnr = await api.getMyCourseEnrollment(selectedCourse.id);
          setMyGroupId(myEnr.current_tutorial_group_id || null);
        } catch {
          setMyGroupId(null);
        }
      }
    } catch (e: any) {
      setRosterError(e instanceof ApiError ? e.message : 'שגיאה בטעינת נתוני סגל וקבוצות');
    } finally {
      setLoadingRoster(false);
    }
  }, [selectedCourse.id, isStaff]);

  useEffect(() => {
    if (activeTab === 'groups_staff' || activeTab === 'overview') {
      loadRosterData();
    }
  }, [activeTab, loadRosterData]);

  const jumpToLessonTab = (lessonId: string, tab: CourseWorkspaceTab) => {
    onSelectLesson(lessonId);
    onSelectTab(tab);
  };

  const handleTransferSubmit = async () => {
    if (!transferTarget || !transferStudentId) return;
    setTransferLoading(true);
    setTransferMsg(null);
    try {
      await api.transferTutorialGroup({
        student_id: transferStudentId,
        course_id: selectedCourse.id,
        new_tutorial_group_id: transferTarget.groupId,
      });
      setTransferMsg({ type: 'ok', text: `הסטודנט הועבר בהצלחה לקבוצה ${transferTarget.groupName}` });
      await loadRosterData();
    } catch (e: any) {
      setTransferMsg({ type: 'err', text: e instanceof ApiError ? e.message : 'שגיאה בהעברת הסטודנט' });
    } finally {
      setTransferLoading(false);
    }
  };

  const handleSaveCourseSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingSettings(true);
    setSettingsMsg(null);
    try {
      await api.updateCourse(selectedCourse.id, {
        name: courseName.trim(),
        description: courseDesc.trim(),
        is_active: courseActive,
      });
      await onRefreshAcademicData();
      setSettingsMsg({ type: 'ok', text: 'הגדרות הקורס נשמרו בהצלחה' });
    } catch (e: any) {
      setSettingsMsg({ type: 'err', text: e instanceof ApiError ? e.message : 'שגיאה בשמירת הגדרות הקורס' });
    } finally {
      setSavingSettings(false);
    }
  };

  const handleToggleLessonFlag = async (
    lesson: Lesson,
    flag: 'attendance_enabled' | 'polls_enabled' | 'comments_enabled' | 'ai_summary_enabled'
  ) => {
    setTogglingLessonId(lesson.id);
    try {
      await api.updateLesson(selectedCourse.id, lesson.id, { [flag]: !lesson[flag] });
      await onRefreshAcademicData();
    } catch (e: any) {
      setSettingsMsg({ type: 'err', text: e instanceof ApiError ? e.message : 'שגיאה בעדכון השיעור' });
    } finally {
      setTogglingLessonId(null);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Breadcrumbs + Back to courses */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2 text-xs text-slate-500">
          <button
            onClick={() => onNavigate('dashboard')}
            className="hover:text-ariel-accent font-medium transition-colors"
          >
            לוח בקרה
          </button>
          <span>/</span>
          <button
            onClick={() => onNavigate('courses')}
            className="hover:text-ariel-accent font-medium transition-colors"
          >
            הקורסים שלי
          </button>
          <span>/</span>
          <span className="font-bold text-slate-800">{selectedCourse.name}</span>
        </div>

        <button
          onClick={() => onNavigate('courses')}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-ariel-accent bg-white border border-slate-200 px-3 py-1.5 rounded-xl shadow-sm transition-colors"
        >
          <ArrowRight className="w-3.5 h-3.5" />
          כל הקורסים
        </button>
      </div>

      {/* Course Context Header */}
      <div
        className="rounded-3xl p-6 text-white shadow-lg relative overflow-hidden"
        style={{ background: 'linear-gradient(135deg, #003366 0%, #002244 60%, #1a3a6b 100%)' }}
      >
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 relative z-10">
          <div className="space-y-1.5 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-mono font-bold px-2.5 py-0.5 rounded-md bg-white/15 border border-white/20 text-blue-100">
                <bdi>{selectedCourse.code}</bdi>
              </span>
              <span className="text-xs text-blue-200">
                <bdi>{selectedCourse.academic_year}</bdi>
              </span>
              <span
                className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                  selectedCourse.is_active ? 'bg-emerald-500/25 text-emerald-100' : 'bg-slate-500/30 text-slate-200'
                }`}
              >
                {selectedCourse.is_active ? 'קורס פעיל' : 'לא פעיל'}
              </span>
            </div>
            <h1 className="text-xl sm:text-2xl font-black font-display tracking-tight break-words">{selectedCourse.name}</h1>
            {selectedCourse.description && (
              <p className="text-xs text-blue-100/80 max-w-2xl line-clamp-2">{selectedCourse.description}</p>
            )}
          </div>

          {/* Course Switcher */}
          {courses.length > 1 && (
            <div className="flex-shrink-0">
              <label className="block text-[11px] text-blue-200 mb-1">החלף קורס</label>
              <select
                value={selectedCourse.id}
                onChange={(e) => onSelectCourse(e.target.value)}
                className="bg-white/10 border border-white/20 text-white rounded-xl px-3 py-2 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-blue-300 [&>option]:text-slate-900"
              >
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>

      {/* RTL Secondary Navigation Bar (wraps cleanly so no tabs clip off-screen) */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-1.5 grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-1">
        {visibleTabs.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => onSelectTab(tab.id)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all ${
                isActive
                  ? 'bg-ariel-blue text-white shadow-sm'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              {tab.icon}
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* ── Tab 1: Course Overview ───────────────────────────────────────── */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Active / Next Lesson Banner */}
          {nextOrActiveLesson && (
            <div className="bg-white rounded-2xl border border-blue-200 shadow-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span
                    className={`w-2.5 h-2.5 rounded-full ${
                      nextOrActiveLesson.status === 'ACTIVE' ? 'bg-emerald-500 animate-pulse' : 'bg-blue-500'
                    }`}
                  />
                  <span className="text-xs font-bold text-blue-700">
                    {nextOrActiveLesson.status === 'ACTIVE' ? 'שיעור פעיל כעת' : 'השיעור הבא / האחרון'}
                  </span>
                </div>
                <h3 className="text-base font-bold text-slate-900">{nextOrActiveLesson.title}</h3>
                <p className="text-xs text-slate-500">
                  {new Date(nextOrActiveLesson.scheduled_start_time).toLocaleString('he-IL', {
                    dateStyle: 'medium',
                    timeStyle: 'short',
                  })}
                  {nextOrActiveLesson.room ? ` • חדר ${nextOrActiveLesson.room}` : ''}
                </p>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                {onOpenLesson && (
                  <button
                    onClick={() => onOpenLesson(selectedCourse.id, nextOrActiveLesson.id, 'overview')}
                    className="px-3.5 py-2 rounded-xl bg-ariel-navy hover:bg-slate-800 text-white text-xs font-bold flex items-center gap-1.5 transition-colors"
                  >
                    <BookOpen className="w-3.5 h-3.5" />
                    פתח סביבת שיעור
                  </button>
                )}
                {nextOrActiveLesson.attendance_enabled && (
                  <button
                    onClick={() =>
                      onOpenLesson
                        ? onOpenLesson(selectedCourse.id, nextOrActiveLesson.id, 'attendance')
                        : jumpToLessonTab(nextOrActiveLesson.id, 'attendance')
                    }
                    className="px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center gap-1.5 transition-colors"
                  >
                    <QrCode className="w-3.5 h-3.5" />
                    נוכחות
                  </button>
                )}
                {nextOrActiveLesson.polls_enabled && (
                  <button
                    onClick={() =>
                      onOpenLesson
                        ? onOpenLesson(selectedCourse.id, nextOrActiveLesson.id, 'polls')
                        : jumpToLessonTab(nextOrActiveLesson.id, 'polls')
                    }
                    className="px-3 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold flex items-center gap-1.5 transition-colors"
                  >
                    <BarChart3 className="w-3.5 h-3.5" />
                    סקרים
                  </button>
                )}
                {nextOrActiveLesson.comments_enabled && (
                  <button
                    onClick={() =>
                      onOpenLesson
                        ? onOpenLesson(selectedCourse.id, nextOrActiveLesson.id, 'questions')
                        : jumpToLessonTab(nextOrActiveLesson.id, 'questions')
                    }
                    className="px-3 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold flex items-center gap-1.5 transition-colors"
                  >
                    <MessageSquare className="w-3.5 h-3.5" />
                    שאלות
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Honest Course Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5">
              <div className="text-xs text-slate-500 font-medium">שיעורים ותרגולים זמינים לך</div>
              <div className="text-2xl font-black text-slate-900 mt-1">{courseLessons.length}</div>
              <div className="text-[11px] text-slate-400 mt-1">
                {courseLessons.filter((l) => l.status === 'ACTIVE').length} פעילים כעת
              </div>
            </div>
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5">
              <div className="text-xs text-slate-500 font-medium">קבוצות תרגול בקורס</div>
              <div className="text-2xl font-black text-slate-900 mt-1">
                {selectedCourse.tutorial_groups?.length || 0}
              </div>
              <div className="text-[11px] text-slate-400 mt-1">לפי הגדרות הקורס</div>
            </div>
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5">
              <div className="text-xs text-slate-500 font-medium">סגל הקורס</div>
              <div className="text-2xl font-black text-slate-900 mt-1">{staffMembers.length}</div>
              <div className="text-[11px] text-slate-400 mt-1">מרצים ומתרגלים משויכים</div>
            </div>
          </div>
        </div>
      )}

      {/* ── Tab 2: Lessons & Meetings (Contextual Lesson Panel) ──────────── */}
      {activeTab === 'lessons' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-3">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Calendar className="w-5 h-5 text-blue-600" />
              שיעורים ומפגשים ({courseLessons.length})
            </h2>
            {courseLessons.length === 0 ? (
              <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-slate-400 text-sm">
                אין שיעורים זמינים עבורך בקורס זה
              </div>
            ) : (
              courseLessons.map((lesson) => {
                const isSelected = selectedLessonId === lesson.id;
                return (
                  <div
                    key={lesson.id}
                    onClick={() => onSelectLesson(lesson.id)}
                    className={`cursor-pointer rounded-2xl transition-all ${
                      isSelected ? 'ring-2 ring-ariel-accent' : ''
                    }`}
                  >
                    <LessonCard lesson={lesson} />
                  </div>
                );
              })
            )}
          </div>

          {/* Contextual Lesson Panel */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 h-fit sticky top-20 space-y-4">
            <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
              פרטי שיעור ופעולות
            </h3>
            {!activeLesson ? (
              <p className="text-xs text-slate-400 py-6 text-center">
                בחר שיעור מהרשימה כדי לגשת לנוכחות, סקרים או שאלות של אותו שיעור.
              </p>
            ) : (
              <div className="space-y-4">
                <div>
                  <div className="text-xs font-semibold text-blue-600">
                    {activeLesson.lesson_type === 'TUTORIAL' ? 'תרגול' : 'הרצאה'}
                  </div>
                  <div className="text-base font-bold text-slate-900 mt-0.5">{activeLesson.title}</div>
                  <div className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5" />
                    {new Date(activeLesson.scheduled_start_time).toLocaleString('he-IL', {
                      dateStyle: 'short',
                      timeStyle: 'short',
                    })}
                  </div>
                  {activeLesson.room && (
                    <div className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5" />
                      חדר <bdi>{activeLesson.room}</bdi>
                    </div>
                  )}
                </div>

                <div className="space-y-2 pt-2 border-t border-slate-100">
                  {onOpenLesson && (
                    <button
                      onClick={() => onOpenLesson(selectedCourse.id, activeLesson.id, 'overview')}
                      className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-ariel-navy hover:bg-slate-800 text-white text-xs font-bold transition-colors"
                    >
                      <span className="flex items-center gap-2">
                        <BookOpen className="w-4 h-4" />
                        פתח סביבת שיעור מלאה
                      </span>
                      <span>←</span>
                    </button>
                  )}
                  <button
                    disabled={!activeLesson.attendance_enabled}
                    onClick={() =>
                      onOpenLesson
                        ? onOpenLesson(selectedCourse.id, activeLesson.id, 'attendance')
                        : jumpToLessonTab(activeLesson.id, 'attendance')
                    }
                    className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 disabled:opacity-40 text-emerald-800 text-xs font-bold transition-colors"
                  >
                    <span className="flex items-center gap-2">
                      <QrCode className="w-4 h-4" />
                      נוכחות בשיעור זה
                    </span>
                    <span>←</span>
                  </button>
                  <button
                    disabled={!activeLesson.polls_enabled}
                    onClick={() =>
                      onOpenLesson
                        ? onOpenLesson(selectedCourse.id, activeLesson.id, 'polls')
                        : jumpToLessonTab(activeLesson.id, 'polls')
                    }
                    className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-indigo-50 hover:bg-indigo-100 disabled:opacity-40 text-indigo-800 text-xs font-bold transition-colors"
                  >
                    <span className="flex items-center gap-2">
                      <BarChart3 className="w-4 h-4" />
                      סקרים בשיעור זה
                    </span>
                    <span>←</span>
                  </button>
                  <button
                    disabled={!activeLesson.comments_enabled}
                    onClick={() =>
                      onOpenLesson
                        ? onOpenLesson(selectedCourse.id, activeLesson.id, 'questions')
                        : jumpToLessonTab(activeLesson.id, 'questions')
                    }
                    className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-blue-50 hover:bg-blue-100 disabled:opacity-40 text-blue-800 text-xs font-bold transition-colors"
                  >
                    <span className="flex items-center gap-2">
                      <MessageSquare className="w-4 h-4" />
                      שאלות והערות בשיעור זה
                    </span>
                    <span>←</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Tab 3: Attendance (Reused Stage 2 View) ──────────────────────── */}
      {activeTab === 'attendance' && (
        <AttendanceView
          currentUser={currentUser}
          courses={[selectedCourse]}
          lessons={courseLessons}
          onNavigate={onNavigate}
          embedded
          initialLessonId={selectedLessonId}
          onSelectLesson={onSelectLesson}
        />
      )}

      {/* ── Tab 4: Polls (Reused Stage 3 View) ───────────────────────────── */}
      {activeTab === 'polls' && (
        <PollsView
          currentUser={currentUser}
          courses={[selectedCourse]}
          lessons={courseLessons}
          onNavigate={onNavigate}
          embedded
          initialLessonId={selectedLessonId}
          onSelectLesson={onSelectLesson}
        />
      )}

      {/* ── Tab 5: Questions & Comments (Reused Stage 3 View) ────────────── */}
      {activeTab === 'questions' && (
        <QuestionsView
          currentUser={currentUser}
          courses={[selectedCourse]}
          lessons={courseLessons}
          onNavigate={onNavigate}
          embedded
          initialLessonId={selectedLessonId}
          onSelectLesson={onSelectLesson}
        />
      )}

      {/* ── Tab 6: AI Summary & Feedback (Stage 4 Placeholder) ───────────── */}
      {activeTab === 'ai_insights' && isCourseManager && (
        <AiInsightsView onNavigate={onNavigate} embedded />
      )}

      {/* ── Tab 7: Assignments & Homework (Stage 5 Placeholder) ──────────── */}
      {activeTab === 'homework' && <HomeworkView onNavigate={onNavigate} embedded />}

      {/* ── Tab 8: Tutorial Groups & Staff ───────────────────────────────── */}
      {activeTab === 'groups_staff' && (
        <div className="space-y-6">
          {rosterError && (
            <div className="flex items-center gap-2 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">
              <AlertCircle className="w-4 h-4" />
              {rosterError}
            </div>
          )}

          {/* Tutorial Groups */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-6 space-y-4">
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Users className="w-5 h-5 text-blue-600" />
              קבוצות תרגול ({selectedCourse.tutorial_groups?.length || 0})
            </h3>
            {(!selectedCourse.tutorial_groups || selectedCourse.tutorial_groups.length === 0) ? (
              <p className="text-sm text-slate-400">אין קבוצות תרגול מוגדרות בקורס זה</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {selectedCourse.tutorial_groups.map((group) => (
                  <div
                    key={group.id}
                    className="bg-slate-50 rounded-2xl p-4 border border-slate-200 flex items-start justify-between gap-3"
                  >
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-bold text-slate-900 text-sm">{group.name}</span>
                        {role === 'student' && myGroupId === group.id && (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 text-[11px] font-bold">
                            הקבוצה שלי
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-500 mt-1">
                        חדר: {group.room ? <bdi>{group.room}</bdi> : 'טרם נקבע'} • קיבולת: {group.max_students}
                      </div>
                    </div>
                    {isCourseManager && (
                      <button
                        onClick={() => {
                          setTransferTarget({ groupId: group.id, groupName: group.name });
                          setTransferStudentId('');
                          setTransferMsg(null);
                        }}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-blue-50 hover:text-blue-700 transition-colors"
                      >
                        <ArrowLeftRight className="w-3.5 h-3.5" />
                        העבר סטודנט
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Course Staff */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-6 space-y-4">
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <BookOpen className="w-5 h-5 text-indigo-600" />
              סגל הקורס
            </h3>
            {loadingRoster ? (
              <div className="flex items-center gap-2 text-slate-400 text-sm">
                <Loader2 className="w-4 h-4 animate-spin" />
                טוען סגל...
              </div>
            ) : staffMembers.length === 0 ? (
              <p className="text-sm text-slate-400">אין אנשי סגל משויכים</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {staffMembers.map((m, idx) => (
                  <div key={`${m.user_id}-${idx}`} className="py-3 flex items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-semibold text-slate-900">{m.full_name}</div>
                      <div className="text-xs text-slate-400"><bdi>{m.email}</bdi></div>
                    </div>
                    <span className="text-xs px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 font-semibold">
                      {m.scope === 'tutorial_group'
                        ? `מתרגל • ${m.tutorial_group_name || ''}`
                        : 'מרצה / סגל קורס'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Staff-only Student Roster */}
          {isStaff && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-6 space-y-4">
              <h3 className="text-base font-bold text-slate-900">
                רשימת סטודנטים מורשית ({students.length})
              </h3>
              {students.length === 0 ? (
                <p className="text-sm text-slate-400">אין סטודנטים רשומים בהרשאת הצפייה שלך</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-right text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 font-semibold">שם מלא</th>
                        <th className="py-2 font-semibold">דוא״ל</th>
                        <th className="py-2 font-semibold">קבוצת תרגול</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {students.map((s) => (
                        <tr key={s.user_id}>
                          <td className="py-2.5 font-medium text-slate-800">{s.full_name}</td>
                          <td className="py-2.5 text-slate-500"><bdi>{s.email}</bdi></td>
                          <td className="py-2.5 text-slate-600">{s.current_tutorial_group_name || 'לא משויך'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Transfer Modal */}
          {transferTarget && isCourseManager && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
              <div className="bg-white rounded-3xl shadow-2xl w-full max-w-md border border-slate-200 p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-base font-bold text-slate-900">
                    העברת סטודנט לקבוצה: {transferTarget.groupName}
                  </h4>
                  <button onClick={() => setTransferTarget(null)} className="text-slate-400 hover:text-slate-700">
                    <X className="w-5 h-5" />
                  </button>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">בחר סטודנט</label>
                  <select
                    value={transferStudentId}
                    onChange={(e) => setTransferStudentId(e.target.value)}
                    className="w-full border border-slate-300 rounded-xl px-3 py-2 text-sm"
                  >
                    <option value="">— בחר סטודנט מהקורס —</option>
                    {students.map((s) => (
                      <option key={s.user_id} value={s.user_id}>
                        {s.full_name} ({s.current_tutorial_group_name || 'ללא קבוצה'})
                      </option>
                    ))}
                  </select>
                </div>

                {transferMsg && (
                  <div
                    className={`p-3 rounded-xl text-xs flex items-center gap-2 ${
                      transferMsg.type === 'ok' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
                    }`}
                  >
                    {transferMsg.type === 'ok' ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
                    {transferMsg.text}
                  </div>
                )}

                <div className="flex justify-end gap-2">
                  <button
                    onClick={() => setTransferTarget(null)}
                    className="px-4 py-2 text-xs text-slate-500 hover:text-slate-700"
                  >
                    סגור
                  </button>
                  <button
                    onClick={handleTransferSubmit}
                    disabled={transferLoading || !transferStudentId}
                    className="px-4 py-2 bg-ariel-blue hover:bg-blue-900 disabled:opacity-50 text-white text-xs font-bold rounded-xl flex items-center gap-1.5"
                  >
                    {transferLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                    בצע העברה
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Tab 9: Course Settings (Lecturer / Admin / PO Only) ──────────── */}
      {activeTab === 'settings' && isCourseManager && (
        <div className="space-y-6">
          <form
            onSubmit={handleSaveCourseSettings}
            className="bg-white rounded-2xl border border-slate-200 shadow-card p-6 space-y-4"
          >
            <h3 className="text-base font-bold text-slate-900">הגדרות הקורס</h3>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">שם הקורס</label>
              <input
                value={courseName}
                onChange={(e) => setCourseName(e.target.value)}
                className="w-full border border-slate-300 rounded-xl px-3 py-2 text-sm"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">תיאור</label>
              <textarea
                rows={3}
                value={courseDesc}
                onChange={(e) => setCourseDesc(e.target.value)}
                className="w-full border border-slate-300 rounded-xl px-3 py-2 text-sm"
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={courseActive}
                onChange={(e) => setCourseActive(e.target.checked)}
                className="accent-ariel-blue"
              />
              <span>קורס פעיל</span>
            </label>

            {settingsMsg && (
              <div
                className={`p-3 rounded-xl text-xs ${
                  settingsMsg.type === 'ok' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
                }`}
              >
                {settingsMsg.text}
              </div>
            )}

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={savingSettings}
                className="px-4 py-2 bg-ariel-blue hover:bg-blue-900 disabled:opacity-50 text-white text-xs font-bold rounded-xl flex items-center gap-2"
              >
                {savingSettings && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                שמור שינויים
              </button>
            </div>
          </form>

          {/* Lesson Feature Flags */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-6 space-y-4">
            <h3 className="text-base font-bold text-slate-900">הרשאות מודולים לפי שיעור</h3>
            <div className="divide-y divide-slate-100">
              {courseLessons.map((lesson) => (
                <div key={lesson.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-slate-900">{lesson.title}</div>
                    <div className="text-xs text-slate-400">
                      {lesson.lesson_type === 'TUTORIAL' ? 'תרגול' : 'הרצאה'}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    {(
                      [
                        ['attendance_enabled', 'נוכחות'],
                        ['polls_enabled', 'סקרים'],
                        ['comments_enabled', 'הערות'],
                        ['ai_summary_enabled', 'סיכום AI'],
                      ] as const
                    ).map(([flag, label]) => (
                      <button
                        key={flag}
                        disabled={togglingLessonId === lesson.id}
                        onClick={() => handleToggleLessonFlag(lesson, flag)}
                        className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors ${
                          lesson[flag]
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : 'bg-slate-100 text-slate-400 border-slate-200'
                        }`}
                      >
                        {label}: {lesson[flag] ? 'פעיל' : 'כבוי'}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
