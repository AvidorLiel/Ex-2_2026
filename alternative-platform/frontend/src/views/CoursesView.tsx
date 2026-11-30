import React, { useState } from 'react';
import { Course, Lesson, NavigationSection, User } from '../types';
import { CourseCard } from '../components/CourseCard';
import { LessonCard } from '../components/LessonCard';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { api } from '../services/api';
import {
  Users,
  Calendar,
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  ArrowLeftRight,
  BookOpen,
} from 'lucide-react';

interface CoursesViewProps {
  currentUser: User;
  courses: Course[];
  lessons: Lesson[];
  onNavigate: (section: NavigationSection) => void;
  onOpenCourse?: (courseId: string) => void;
}

interface TransferState {
  groupId: string;
  groupName: string;
  studentId: string;
  isLoading: boolean;
  error: string | null;
  success: string | null;
}

export const CoursesView: React.FC<CoursesViewProps> = ({
  currentUser,
  courses,
  lessons,
  onNavigate,
  onOpenCourse,
}) => {
  const isCourseManager = ['project_owner', 'administrator', 'lecturer'].includes(currentUser.active_role);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(courses[0] ?? null);
  const [transfer, setTransfer] = useState<TransferState | null>(null);

  const courseLessons = selectedCourse
    ? lessons.filter(l => l.course_id === selectedCourse.id)
    : [];

  // ── Open transfer dialog ────────────────────────────────
  const openTransfer = (groupId: string, groupName: string) => {
    setTransfer({ groupId, groupName, studentId: '', isLoading: false, error: null, success: null });
  };

  // ── Submit real API call ────────────────────────────────
  const handleTransferSubmit = async () => {
    if (!transfer || !selectedCourse) return;
    const studentId = transfer.studentId.trim();
    if (!studentId) {
      setTransfer(prev => prev ? { ...prev, error: 'נא להזין מזהה סטודנט' } : null);
      return;
    }

    setTransfer(prev => prev ? { ...prev, isLoading: true, error: null, success: null } : null);

    try {
      await api.transferTutorialGroup({
        student_id: studentId,
        course_id: selectedCourse.id,
        new_tutorial_group_id: transfer.groupId,
      });
      setTransfer(prev =>
        prev
          ? { ...prev, isLoading: false, success: `הסטודנט הועבר בהצלחה לקבוצה: ${prev.groupName}` }
          : null
      );
    } catch (err: any) {
      setTransfer(prev =>
        prev
          ? { ...prev, isLoading: false, error: err.message || 'שגיאה בהעברת הסטודנט' }
          : null
      );
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <Breadcrumbs items={[{ label: 'קורסים ושיעורים' }]} onNavigate={onNavigate} />

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold font-display text-slate-900">קורסים ושיעורים</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            צפייה ברשימת הקורסים, קבוצות התרגול והשיעורים המשויכים
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-500 bg-slate-100 px-3 py-2 rounded-xl">
          <BookOpen className="w-4 h-4" />
          <span>{courses.length} קורסים מה-Backend</span>
        </div>
      </div>

      {/* Empty state */}
      {courses.length === 0 && (
        <div className="bg-white rounded-3xl border border-slate-200 shadow-card p-14 text-center space-y-4">
          <BookOpen className="w-12 h-12 text-slate-200 mx-auto" />
          <h2 className="text-lg font-bold text-slate-500">אין קורסים זמינים</h2>
          <p className="text-sm text-slate-400">הקורסים יופיעו כאן לאחר יצירתם בשרת</p>
        </div>
      )}

      {/* Course grid */}
      {courses.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {courses.map(course => (
            <CourseCard
              key={course.id}
              course={course}
              selected={selectedCourse?.id === course.id}
              onSelect={c => {
                setSelectedCourse(c);
                onOpenCourse?.(c.id);
              }}
            />
          ))}
        </div>
      )}

      {/* Selected course detail */}
      {selectedCourse && (
        <div className="bg-white rounded-3xl border border-slate-200 shadow-card overflow-hidden">
          {/* Course header */}
          <div className="px-8 pt-7 pb-6 border-b border-slate-100 bg-gradient-to-l from-ariel-light to-white">
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div>
                <div className="flex items-center gap-2 mb-2 flex-wrap">
                  <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-md bg-blue-50 text-blue-700 border border-blue-100">
                    <bdi>{selectedCourse.code}</bdi>
                  </span>
                  <span className="text-xs text-slate-500">
                    <bdi>{selectedCourse.academic_year}</bdi>
                  </span>
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
                    selectedCourse.is_active
                      ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                      : 'bg-slate-100 text-slate-600 border border-slate-200'
                  }`}>
                    {selectedCourse.is_active ? 'פעיל' : 'לא פעיל'}
                  </span>
                </div>
                <h2 className="text-xl font-bold font-display text-slate-900">{selectedCourse.name}</h2>
                {selectedCourse.description && (
                  <p className="text-sm text-slate-600 mt-1 leading-relaxed max-w-2xl">
                    {selectedCourse.description}
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="p-8 space-y-8">
            {/* Tutorial Groups */}
            {selectedCourse.tutorial_groups && selectedCourse.tutorial_groups.length > 0 && (
              <div>
                <h3 className="text-base font-bold font-display text-slate-900 flex items-center gap-2 mb-4">
                  <Users className="w-5 h-5 text-blue-600" />
                  קבוצות תרגול פעילות
                  <span className="text-xs font-normal text-slate-400 font-sans">
                    ({selectedCourse.tutorial_groups.length} קבוצות)
                  </span>
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {selectedCourse.tutorial_groups.map(group => (
                    <div
                      key={group.id}
                      className="bg-slate-50 rounded-2xl p-5 border border-slate-200 hover:border-blue-200 hover:shadow-card-hover transition-all"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <h4 className="font-bold text-slate-900 text-sm mb-1">{group.name}</h4>
                          <div className="text-xs text-slate-500 space-y-0.5">
                            <div>
                              מיקום:{' '}
                              <span className="font-medium text-slate-700">
                                {group.room ? <bdi>{group.room}</bdi> : 'טרם נקבע'}
                              </span>
                            </div>
                            <div>
                              קיבולת:{' '}
                              <span className="font-medium text-slate-700">עד {group.max_students} סטודנטים</span>
                            </div>
                          </div>
                        </div>
                        {isCourseManager && (
                          <button
                            onClick={() => openTransfer(group.id, group.name)}
                            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-blue-50 hover:text-blue-700 hover:border-blue-200 transition-colors shadow-sm flex-shrink-0"
                          >
                            <ArrowLeftRight className="w-3.5 h-3.5" />
                            העבר סטודנט
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Lessons */}
            <div>
              <h3 className="text-base font-bold font-display text-slate-900 flex items-center gap-2 mb-4">
                <Calendar className="w-5 h-5 text-blue-600" />
                שיעורים ותרגולים בקורס
                <span className="text-xs font-normal text-slate-400 font-sans">
                  ({courseLessons.length} שיעורים)
                </span>
              </h3>

              {courseLessons.length === 0 ? (
                <div className="bg-slate-50 rounded-2xl border border-slate-200 p-10 text-center text-slate-400 space-y-2">
                  <Calendar className="w-8 h-8 mx-auto text-slate-300" />
                  <p className="text-sm">אין שיעורים רשומים לקורס זה</p>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {courseLessons.map(lesson => (
                    <LessonCard key={lesson.id} lesson={lesson} />
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── Transfer Dialog ───────────────────────────────── */}
      {isCourseManager && transfer && (
        <>
          <div
            className="fixed inset-0 bg-black/40 z-40 backdrop-blur-sm"
            onClick={() => !transfer.isLoading && setTransfer(null)}
            aria-hidden="true"
          />
          <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            role="dialog"
            aria-modal="true"
            aria-labelledby="transfer-dialog-title"
          >
            <div className="bg-white rounded-3xl shadow-2xl w-full max-w-md border border-slate-200 overflow-hidden animate-fade-in">
              {/* Dialog header */}
              <div className="flex items-center justify-between px-6 py-5 border-b border-slate-100">
                <div>
                  <h2 id="transfer-dialog-title" className="text-base font-bold text-slate-900">
                    העברת סטודנט לקבוצת תרגול
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    יעד: <span className="font-semibold text-slate-700">{transfer.groupName}</span>
                  </p>
                </div>
                <button
                  onClick={() => !transfer.isLoading && setTransfer(null)}
                  disabled={transfer.isLoading}
                  className="p-2 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors disabled:opacity-50"
                  aria-label="סגור"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="px-6 py-5 space-y-4">
                {/* Success state */}
                {transfer.success ? (
                  <div className="flex flex-col items-center gap-4 py-4 text-center">
                    <div className="w-14 h-14 rounded-full bg-emerald-100 flex items-center justify-center">
                      <CheckCircle2 className="w-7 h-7 text-emerald-600" />
                    </div>
                    <div>
                      <p className="font-bold text-slate-900 mb-1">ההעברה הושלמה בהצלחה</p>
                      <p className="text-sm text-slate-600">{transfer.success}</p>
                    </div>
                    <button
                      onClick={() => setTransfer(null)}
                      className="px-5 py-2 bg-emerald-600 text-white text-sm font-bold rounded-xl hover:bg-emerald-700 transition-colors"
                    >
                      סגור
                    </button>
                  </div>
                ) : (
                  <>
                    {/* Error */}
                    {transfer.error && (
                      <div className="flex items-start gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-800">
                        <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                        <span>{transfer.error}</span>
                      </div>
                    )}

                    {/* Input */}
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                        מזהה סטודנט <span className="text-red-500">*</span>
                      </label>
                      <input
                        type="text"
                        value={transfer.studentId}
                        onChange={e =>
                          setTransfer(prev =>
                            prev ? { ...prev, studentId: e.target.value, error: null } : null
                          )
                        }
                        disabled={transfer.isLoading}
                        placeholder="UUID של הסטודנט..."
                        className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-ariel-accent focus:border-transparent disabled:opacity-50 bg-slate-50"
                        dir="ltr"
                      />
                      <p className="text-[11px] text-slate-400 mt-1.5 leading-relaxed">
                        היסטוריית הנוכחות וכל הרשומות ישמרו. ההעברה תחול משעת הביצוע בלבד.
                      </p>
                    </div>

                    {/* Actions */}
                    <div className="flex gap-3 pt-2">
                      <button
                        onClick={handleTransferSubmit}
                        disabled={transfer.isLoading || !transfer.studentId.trim()}
                        className="flex-1 flex items-center justify-center gap-2 py-2.5 bg-ariel-blue text-white text-sm font-bold rounded-xl hover:bg-ariel-navy transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {transfer.isLoading ? (
                          <>
                            <Loader2 className="w-4 h-4 animate-spin" />
                            מעביר...
                          </>
                        ) : (
                          <>
                            <ArrowLeftRight className="w-4 h-4" />
                            בצע העברה
                          </>
                        )}
                      </button>
                      <button
                        onClick={() => setTransfer(null)}
                        disabled={transfer.isLoading}
                        className="px-4 py-2.5 border border-slate-200 text-slate-700 text-sm font-semibold rounded-xl hover:bg-slate-50 transition-colors disabled:opacity-50"
                      >
                        ביטול
                      </button>
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
