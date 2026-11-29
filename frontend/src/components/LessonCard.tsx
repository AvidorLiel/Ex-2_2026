import React from 'react';
import { Lesson } from '../types';
import { Clock, MapPin, QrCode, BarChart3, MessageSquare, Sparkles } from 'lucide-react';

interface LessonCardProps {
  lesson: Lesson;
}

export const LessonCard: React.FC<LessonCardProps> = ({ lesson }) => {
  const getStatusConfig = (status: string) => {
    switch (status) {
      case 'ACTIVE':
        return {
          label: 'פעיל כעת',
          cls: 'bg-emerald-100 text-emerald-800 border-emerald-300',
          dot: 'bg-emerald-500 animate-pulse',
        };
      case 'SCHEDULED':
        return { label: 'מתוכנן', cls: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-400' };
      case 'COMPLETED':
        return { label: 'הסתיים', cls: 'bg-slate-100 text-slate-600 border-slate-200', dot: 'bg-slate-400' };
      case 'CANCELLED':
        return { label: 'בוטל', cls: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-400' };
      default:
        return { label: status, cls: 'bg-slate-100 text-slate-600 border-slate-200', dot: 'bg-slate-400' };
    }
  };

  const statusCfg = getStatusConfig(lesson.status);

  const startDate = new Date(lesson.scheduled_start_time);
  const endDate   = new Date(lesson.scheduled_end_time);
  const timeStr   = `${startDate.toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit' })} – ${endDate.toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit' })}`;
  const dateStr   = startDate.toLocaleDateString('he-IL', { weekday: 'long', day: 'numeric', month: 'numeric', year: 'numeric' });

  const isActive = lesson.status === 'ACTIVE';

  return (
    <div
      className={`bg-white rounded-2xl border p-5 transition-all duration-200 hover:shadow-card-hover ${
        isActive
          ? 'border-emerald-300 shadow-sm ring-1 ring-emerald-200'
          : 'border-slate-200 shadow-card'
      }`}
    >
      {/* Top row: type + status badges */}
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="flex items-center gap-2 flex-wrap">
          <span className={`text-xs font-bold px-2 py-0.5 rounded-md border ${
            lesson.lesson_type === 'LECTURE'
              ? 'bg-indigo-50 text-indigo-700 border-indigo-100'
              : 'bg-amber-50 text-amber-700 border-amber-100'
          }`}>
            {lesson.lesson_type === 'LECTURE' ? '📚 הרצאה' : '🧮 תרגול'}
          </span>
          <span className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-md border ${statusCfg.cls}`}>
            <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${statusCfg.dot}`} />
            {statusCfg.label}
          </span>
        </div>
      </div>

      {/* Title */}
      <h4 className="text-sm font-bold text-slate-900 leading-snug mb-3">{lesson.title}</h4>

      {/* Time & Location */}
      <div className="bg-slate-50 rounded-xl px-3 py-2.5 border border-slate-100 space-y-1.5 mb-4 text-xs text-slate-600">
        <div className="flex items-center gap-2">
          <Clock className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
          <span>{dateStr}</span>
          <span className="text-slate-300">|</span>
          <bdi className="font-semibold">{timeStr}</bdi>
        </div>
        {lesson.room && (
          <div className="flex items-center gap-2">
            <MapPin className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
            <span>
              חדר: <bdi className="font-medium">{lesson.room}</bdi>
              {' '}
              <span className="text-slate-400">(רדיוס: {lesson.allowed_radius_meters}מ׳)</span>
            </span>
          </div>
        )}
      </div>

      {/* Feature flags */}
      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="text-[10px] font-semibold text-slate-400 ml-1">פעיל:</span>
        {lesson.attendance_enabled && (
          <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-100 font-semibold">
            <QrCode className="w-2.5 h-2.5" /> נוכחות
          </span>
        )}
        {lesson.polls_enabled && (
          <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-100 font-semibold">
            <BarChart3 className="w-2.5 h-2.5" /> סקרים
          </span>
        )}
        {lesson.comments_enabled && (
          <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-purple-50 text-purple-700 border border-purple-100 font-semibold">
            <MessageSquare className="w-2.5 h-2.5" /> שאלות
          </span>
        )}
        {lesson.ai_summary_enabled && (
          <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-100 font-semibold">
            <Sparkles className="w-2.5 h-2.5" /> AI
          </span>
        )}
        {!lesson.attendance_enabled && !lesson.polls_enabled && !lesson.comments_enabled && !lesson.ai_summary_enabled && (
          <span className="text-[10px] text-slate-400 italic">אין רכיבים פעילים</span>
        )}
      </div>
    </div>
  );
};
