import React from 'react';
import { User, Course, CourseWorkspaceTab, Lesson, NavigationSection } from '../types';
import {
  BookOpen,
  Clock,
  Calendar,
  QrCode,
  MessageSquare,
  Sparkles,
  BarChart3,
  Users,
  ArrowLeft,
  FileText,
  CheckCircle,
  AlertCircle,
} from 'lucide-react';
import { LessonCard } from '../components/LessonCard';
import { StatCard } from '../components/StatCard';

interface DashboardViewProps {
  currentUser: User;
  courses: Course[];
  lessons: Lesson[];
  onNavigate: (section: NavigationSection) => void;
  onOpenCourse?: (courseId: string, tab?: CourseWorkspaceTab, lessonId?: string) => void;
}

// ── Role-specific welcome messages ───────────────────────
const WELCOME_MESSAGES: Record<string, string> = {
  student:           'ברוך הבא למרחב הלמידה שלך. עקוב אחרי שיעורים, השתתף בסקרים ושאל שאלות.',
  lecturer:          'לוח הבקרה הפדגוגי שלך. נהל שיעורים, עקוב אחרי נוכחות ושקוף תובנות AI.',
  teaching_assistant:'מרכז ניהול התרגולים. עקוב אחרי קבוצות התרגול המשויכות אליך.',
  administrator:     'גישה גלובלית: כלל הקורסים, הסטטיסטיקות ומצב המערכת.',
  project_owner:     'לוח ניהול ראשי: פיקוח גלובלי על כלל הפלטפורמה, קורסים ומשתמשים.',
};

const ROLE_LABELS: Record<string, string> = {
  student:           'סטודנט',
  lecturer:          'מרצה',
  teaching_assistant:'מתרגל',
  administrator:     'מנהל מערכת',
  project_owner:     'מנהל פרויקט',
};

// ── Next scheduled lesson ─────────────────────────────────
const getNextLesson = (lessons: Lesson[]): Lesson | null => {
  const upcoming = lessons
    .filter(l => l.status === 'SCHEDULED' || l.status === 'ACTIVE')
    .sort((a, b) => new Date(a.scheduled_start_time).getTime() - new Date(b.scheduled_start_time).getTime());
  return upcoming[0] ?? null;
};

// ── Active lessons (currently running) ───────────────────
const getActiveLessons = (lessons: Lesson[]): Lesson[] =>
  lessons.filter(l => l.status === 'ACTIVE');

export const DashboardView: React.FC<DashboardViewProps> = ({
  currentUser,
  courses,
  lessons,
  onNavigate,
  onOpenCourse,
}) => {
  const role = currentUser.active_role;
  const nextLesson = getNextLesson(lessons);
  const activeLessons = getActiveLessons(lessons);
  const welcomeMsg = WELCOME_MESSAGES[role] ?? '';

  // Format time helper
  const formatTime = (iso: string) =>
    new Date(iso).toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit' });
  const formatDate = (iso: string) =>
    new Date(iso).toLocaleDateString('he-IL', { weekday: 'long', day: 'numeric', month: 'numeric' });

  return (
    <div className="space-y-6 animate-fade-in">

      {/* ── Welcome Banner ─────────────────────────────────── */}
      <div
        className="rounded-3xl p-7 text-white shadow-lg relative overflow-hidden"
        style={{ background: 'linear-gradient(135deg, #003366 0%, #002244 50%, #1a3a6b 100%)' }}
      >
        {/* Decorative blobs */}
        <div className="absolute -left-16 -bottom-16 w-64 h-64 bg-blue-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute top-0 left-1/2 w-48 h-48 bg-indigo-500/8 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10">
          <div className="flex items-center gap-2 mb-3 flex-wrap">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-blue-200 text-xs font-semibold">
              <span className="w-1.5 h-1.5 rounded-full bg-blue-300 animate-pulse-dot" />
              סמסטר א׳ תשפ״ז <bdi>(2026-A)</bdi>
            </span>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/10 border border-white/15 text-blue-200 text-xs font-semibold">
              {ROLE_LABELS[role] ?? role}
            </span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black font-display tracking-tight mb-2">
            שלום, {currentUser.full_name} 👋
          </h1>
          <p className="text-blue-100/80 text-sm leading-relaxed max-w-2xl">
            {welcomeMsg}
          </p>
        </div>
      </div>

      {/* ── Active lesson alert ───────────────────────────── */}
      {activeLessons.length > 0 && (
        <div className="bg-emerald-50 border border-emerald-300 rounded-2xl p-4 flex items-center gap-3 shadow-card">
          <div className="w-3 h-3 rounded-full bg-emerald-500 animate-pulse flex-shrink-0" />
          <div className="flex-1 min-w-0">
            <span className="text-sm font-bold text-emerald-900">
              שיעור פעיל עכשיו: {activeLessons[0].title}
            </span>
            <span className="text-xs text-emerald-700 mr-2">
              {formatTime(activeLessons[0].scheduled_start_time)} – {formatTime(activeLessons[0].scheduled_end_time)}
            </span>
          </div>
          <button
            onClick={() =>
              onOpenCourse
                ? onOpenCourse(activeLessons[0].course_id, 'attendance', activeLessons[0].id)
                : onNavigate('attendance')
            }
            className="flex-shrink-0 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 transition-colors"
          >
            {role === 'student' ? 'סמן נוכחות' : 'ניהול נוכחות'}
          </button>
        </div>
      )}

      {/* ── KPI Row ──────────────────────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 sm:gap-4">
        <StatCard
          label="קורסים פעילים"
          value={courses.length}
          icon={<BookOpen className="w-6 h-6" />}
          color="blue"
          hint={courses.length > 0 ? `${courses.length} קורסים ב-API` : undefined}
        />
        <StatCard
          label="שיעורים ותרגולים"
          value={lessons.length}
          icon={<Clock className="w-6 h-6" />}
          color="indigo"
          hint={lessons.length > 0 ? `${activeLessons.length} פעילים כרגע` : undefined}
        />
        <StatCard
          label="סטטוס נוכחות"
          value={null}
          icon={<CheckCircle className="w-6 h-6" />}
          color="emerald"
          comingSoon
          comingSoonLabel="זמין בשלב 2"
        />
        <StatCard
          label="סקירות AI"
          value={null}
          icon={<Sparkles className="w-6 h-6" />}
          color="purple"
          comingSoon
          comingSoonLabel="זמין בשלב 4"
        />
      </div>

      {/* ── Main Content Grid ─────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

        {/* Left column: lessons list */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold font-display text-slate-900 flex items-center gap-2">
              <Calendar className="w-5 h-5 text-blue-600" />
              שיעורים ותרגולים קרובים
            </h2>
            <button
              onClick={() => onNavigate('courses')}
              className="flex items-center gap-1 text-xs font-semibold text-ariel-accent hover:text-ariel-blue transition-colors"
            >
              לכל הקורסים
              <ArrowLeft className="w-3.5 h-3.5" />
            </button>
          </div>

          {lessons.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-10 text-center text-slate-400 space-y-3">
              <Calendar className="w-10 h-10 mx-auto text-slate-300" />
              <p className="text-sm font-medium">אין שיעורים מתוכננים</p>
              <p className="text-xs text-slate-400">שיעורים יופיעו כאן לאחר יצירתם בקורסים</p>
            </div>
          ) : (
            <div className="space-y-3">
              {lessons.slice(0, 5).map(lesson => (
                <LessonCard key={lesson.id} lesson={lesson} />
              ))}
              {lessons.length > 5 && (
                <button
                  onClick={() => onNavigate('courses')}
                  className="w-full py-3 rounded-xl border border-dashed border-slate-300 text-sm text-slate-500 hover:border-ariel-accent hover:text-ariel-accent transition-colors font-medium"
                >
                  + {lessons.length - 5} שיעורים נוספים — לחץ לצפייה מלאה
                </button>
              )}
            </div>
          )}
        </div>

        {/* Right column: role-specific actions + info */}
        <div className="space-y-4">

          {/* Quick Actions */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 pb-2 border-b border-slate-100">
              פעולות מהירות
            </h3>

            {role === 'student' && (
              <div className="space-y-2">
                <ActionButton
                  onClick={() => onNavigate('attendance')}
                  icon={<QrCode className="w-4 h-4" />}
                  label="סריקת QR לנוכחות"
                  color="emerald"
                  badge="שלב 2"
                />
                <ActionButton
                  onClick={() => onNavigate('questions')}
                  icon={<MessageSquare className="w-4 h-4" />}
                  label="שאל שאלה בשיעור"
                  color="blue"
                  badge="שלב 3"
                />
                <ActionButton
                  onClick={() => onNavigate('homework')}
                  icon={<FileText className="w-4 h-4" />}
                  label="המטלות שלי"
                  color="amber"
                  badge="שלב 5"
                />
              </div>
            )}

            {(role === 'lecturer' || role === 'teaching_assistant') && (
              <div className="space-y-2">
                <ActionButton
                  onClick={() => onNavigate('attendance')}
                  icon={<QrCode className="w-4 h-4" />}
                  label="פתיחת סבב נוכחות"
                  color="emerald"
                  badge="שלב 2"
                />
                <ActionButton
                  onClick={() => onNavigate('polls')}
                  icon={<BarChart3 className="w-4 h-4" />}
                  label="יצירת סקר מהיר"
                  color="indigo"
                  badge="שלב 3"
                />
                <ActionButton
                  onClick={() => onNavigate('ai_insights')}
                  icon={<Sparkles className="w-4 h-4" />}
                  label="ניתוח AI לשיעור"
                  color="purple"
                  badge="שלב 4"
                />
              </div>
            )}

            {(role === 'administrator' || role === 'project_owner') && (
              <div className="space-y-2">
                <ActionButton
                  onClick={() => onNavigate('courses')}
                  icon={<BookOpen className="w-4 h-4" />}
                  label="ניהול קורסים ושיעורים"
                  color="blue"
                />
                <ActionButton
                  onClick={() => onNavigate('settings')}
                  icon={<Users className="w-4 h-4" />}
                  label="הגדרות ניהול מערכת"
                  color="slate"
                />
              </div>
            )}
          </div>

          {/* Next lesson card */}
          {nextLesson && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
              <h3 className="text-sm font-bold text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-2">
                <Calendar className="w-4 h-4 text-blue-500" />
                השיעור הבא
              </h3>
              <div className="space-y-1.5">
                <p className="text-sm font-semibold text-slate-900">{nextLesson.title}</p>
                <p className="text-xs text-slate-500">
                  {formatDate(nextLesson.scheduled_start_time)}
                </p>
                <p className="text-xs text-slate-500">
                  {formatTime(nextLesson.scheduled_start_time)} – {formatTime(nextLesson.scheduled_end_time)}
                </p>
                {nextLesson.room && (
                  <p className="text-xs text-slate-500">חדר: <bdi>{nextLesson.room}</bdi></p>
                )}
              </div>
            </div>
          )}

          {/* Courses summary */}
          {courses.length > 0 && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
              <h3 className="text-sm font-bold text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-2">
                <BookOpen className="w-4 h-4 text-blue-500" />
                הקורסים שלי
              </h3>
              <div className="space-y-2">
                {courses.slice(0, 3).map(course => (
                  <button
                    key={course.id}
                    onClick={() => onNavigate('courses')}
                    className="w-full flex items-center justify-between p-2.5 rounded-xl hover:bg-slate-50 transition-colors text-right group"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-slate-800 truncate group-hover:text-ariel-accent transition-colors">
                        {course.name}
                      </p>
                      <p className="text-[11px] text-slate-400 font-mono"><bdi>{course.code}</bdi></p>
                    </div>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-semibold flex-shrink-0 mr-2">
                      {course.tutorial_groups?.length || 0} קבוצות
                    </span>
                  </button>
                ))}
                {courses.length > 3 && (
                  <button
                    onClick={() => onNavigate('courses')}
                    className="w-full text-center text-xs text-ariel-accent hover:text-ariel-blue font-semibold py-1 transition-colors"
                  >
                    + {courses.length - 3} קורסים נוספים
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Security notice */}
          <div className="bg-emerald-50/80 border border-emerald-200 rounded-2xl p-4 text-xs text-emerald-900 leading-relaxed">
            <div className="font-bold mb-1 flex items-center gap-1.5 text-emerald-950">
              <AlertCircle className="w-4 h-4 text-emerald-600" />
              סביבת פיתוח מבודדת
            </div>
            פועל עם נתוני הדגמה סינתטיים בלבד. נתוני סטודנטים אמיתיים מבודדים לחלוטין.
          </div>
        </div>
      </div>
    </div>
  );
};

// ── Helper: ActionButton ─────────────────────────────────
interface ActionButtonProps {
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
  color: 'emerald' | 'blue' | 'indigo' | 'amber' | 'purple' | 'slate';
  badge?: string;
}

const colorMap = {
  emerald: 'bg-emerald-50 text-emerald-800 hover:bg-emerald-100 border-emerald-100',
  blue:    'bg-blue-50 text-blue-800 hover:bg-blue-100 border-blue-100',
  indigo:  'bg-indigo-50 text-indigo-800 hover:bg-indigo-100 border-indigo-100',
  amber:   'bg-amber-50 text-amber-800 hover:bg-amber-100 border-amber-100',
  purple:  'bg-purple-50 text-purple-800 hover:bg-purple-100 border-purple-100',
  slate:   'bg-slate-50 text-slate-700 hover:bg-slate-100 border-slate-100',
};

const ActionButton: React.FC<ActionButtonProps> = ({ onClick, icon, label, color, badge }) => (
  <button
    onClick={onClick}
    className={`w-full flex items-center gap-2.5 p-3 rounded-xl border text-xs font-bold transition-colors text-right ${colorMap[color]}`}
  >
    {icon}
    <span className="flex-1">{label}</span>
    {badge && (
      <span className="text-[10px] px-1.5 py-0.5 rounded bg-black/5 font-semibold opacity-60">
        {badge}
      </span>
    )}
  </button>
);
