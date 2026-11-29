import React from 'react';
import { Course } from '../types';
import { BookOpen, Calendar, Users } from 'lucide-react';

interface CourseCardProps {
  course: Course;
  selected?: boolean;
  onSelect: (course: Course) => void;
}

export const CourseCard: React.FC<CourseCardProps> = ({ course, selected = false, onSelect }) => {
  return (
    <div
      onClick={() => onSelect(course)}
      className={`
        bg-white rounded-2xl border p-6 hover:shadow-card-hover transition-all duration-200 cursor-pointer group relative overflow-hidden
        ${selected
          ? 'border-ariel-accent shadow-card-hover ring-2 ring-ariel-accent/20'
          : 'border-slate-200 shadow-card hover:border-ariel-accent/50'
        }
      `}
      tabIndex={0}
      role="button"
      aria-pressed={selected}
      onKeyDown={e => e.key === 'Enter' && onSelect(course)}
    >
      {/* Left accent bar (RTL: right side of card in LTR, appears on left visually) */}
      <div
        className={`absolute top-0 right-0 w-1 h-full rounded-r transition-all duration-200 ${
          selected ? 'bg-ariel-accent' : 'bg-transparent group-hover:bg-ariel-accent/40'
        }`}
      />

      <div className="flex items-start justify-between gap-4 mb-3">
        <div className="min-w-0">
          <span className={`text-xs font-mono font-bold px-2.5 py-1 rounded-md border ${
            selected
              ? 'bg-blue-50 text-blue-700 border-blue-200'
              : 'bg-slate-50 text-slate-600 border-slate-200 group-hover:bg-blue-50 group-hover:text-blue-700 group-hover:border-blue-100'
          } transition-colors`}>
            <bdi>{course.code}</bdi>
          </span>
          <h3 className={`text-base font-bold mt-2 leading-tight transition-colors ${
            selected ? 'text-ariel-accent' : 'text-slate-900 group-hover:text-ariel-accent'
          }`}>
            {course.name}
          </h3>
        </div>
        <div className={`p-2.5 rounded-xl transition-colors flex-shrink-0 ${
          selected
            ? 'bg-blue-50 text-ariel-accent'
            : 'bg-slate-50 text-slate-400 group-hover:bg-blue-50 group-hover:text-ariel-accent'
        }`}>
          <BookOpen className="w-5 h-5" />
        </div>
      </div>

      <p className="text-sm text-slate-500 line-clamp-2 mb-4 leading-relaxed">
        {course.description || 'אין תיאור זמין לקורס זה'}
      </p>

      <div className="flex items-center justify-between pt-3 border-t border-slate-100 text-xs text-slate-500">
        <div className="flex items-center gap-1.5">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span><bdi>{course.academic_year}</bdi></span>
        </div>
        <div className="flex items-center gap-1.5 font-medium text-slate-700">
          <Users className="w-3.5 h-3.5 text-slate-400" />
          <span>{course.tutorial_groups?.length ?? 0} קבוצות</span>
        </div>
      </div>

      {selected && (
        <div className="mt-3 flex items-center gap-1.5 text-[11px] font-semibold text-ariel-accent">
          <span className="w-1.5 h-1.5 rounded-full bg-ariel-accent" />
          קורס נבחר
        </div>
      )}
    </div>
  );
};
