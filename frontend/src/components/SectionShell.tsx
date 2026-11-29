import React from 'react';
import { Construction, Clock } from 'lucide-react';

interface SectionShellProps {
  /** Hebrew section title */
  title: string;
  /** Short description of what this section will do */
  description: string;
  /** e.g. "שלב 2", "שלב 3" */
  stageLabel: string;
  /** Icon to represent the section */
  icon: React.ReactNode;
  /** Accent color for the icon ring */
  color?: 'blue' | 'emerald' | 'purple' | 'amber' | 'indigo' | 'rose';
  /** Feature bullet points (what will be built) */
  features?: string[];
}

const colorMap = {
  blue:    { ring: 'ring-blue-200',    icon: 'bg-blue-50 text-blue-600',    badge: 'bg-blue-100 text-blue-800 border-blue-200',   bar: 'bg-blue-600' },
  emerald: { ring: 'ring-emerald-200', icon: 'bg-emerald-50 text-emerald-600', badge: 'bg-emerald-100 text-emerald-800 border-emerald-200', bar: 'bg-emerald-600' },
  purple:  { ring: 'ring-purple-200',  icon: 'bg-purple-50 text-purple-600', badge: 'bg-purple-100 text-purple-800 border-purple-200', bar: 'bg-purple-600' },
  amber:   { ring: 'ring-amber-200',   icon: 'bg-amber-50 text-amber-600',  badge: 'bg-amber-100 text-amber-800 border-amber-200',  bar: 'bg-amber-500' },
  indigo:  { ring: 'ring-indigo-200',  icon: 'bg-indigo-50 text-indigo-600', badge: 'bg-indigo-100 text-indigo-800 border-indigo-200', bar: 'bg-indigo-600' },
  rose:    { ring: 'ring-rose-200',    icon: 'bg-rose-50 text-rose-600',   badge: 'bg-rose-100 text-rose-800 border-rose-200',    bar: 'bg-rose-600' },
};

export const SectionShell: React.FC<SectionShellProps> = ({
  title,
  description,
  stageLabel,
  icon,
  color = 'blue',
  features = [],
}) => {
  const c = colorMap[color];

  return (
    <div className="animate-fade-in space-y-6">
      {/* Page Header */}
      <div className="flex items-start gap-4">
        <div className={`w-14 h-14 rounded-2xl ring-4 ${c.ring} flex items-center justify-center flex-shrink-0 ${c.icon}`}>
          {icon}
        </div>
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-2xl font-bold font-display text-slate-900">{title}</h1>
            <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${c.badge}`}>
              {stageLabel}
            </span>
          </div>
          <p className="text-sm text-slate-500 mt-1 leading-relaxed">{description}</p>
        </div>
      </div>

      {/* Main Coming-Soon Card */}
      <div className="bg-white rounded-3xl border border-slate-200 shadow-card overflow-hidden">
        {/* Colored top bar */}
        <div className={`h-1 w-full ${c.bar}`} />

        <div className="p-10 text-center space-y-6">
          {/* Animated placeholder visual */}
          <div className="flex items-center justify-center gap-3">
            <div className="w-16 h-16 rounded-2xl bg-slate-100 flex items-center justify-center">
              <Construction className="w-8 h-8 text-slate-400" />
            </div>
          </div>

          <div className="space-y-2 max-w-md mx-auto">
            <h2 className="text-xl font-bold font-display text-slate-800">
              מודול זה עדיין בפיתוח
            </h2>
            <p className="text-sm text-slate-500 leading-relaxed">
              הפונקציונליות הזו תהיה זמינה ב{stageLabel} של הפרויקט.
              כל הנתונים יישמרו ויהיו זמינים עם השקת המודול.
            </p>
          </div>

          {/* Stage indicator */}
          <div className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-600">
            <Clock className="w-4 h-4 text-slate-400" />
            <span className="font-semibold">מתוכנן ל{stageLabel}</span>
          </div>
        </div>

        {/* Feature list */}
        {features.length > 0 && (
          <div className="border-t border-slate-100 px-8 py-6 bg-slate-50/50">
            <h3 className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-4">
              מה יהיה זמין במודול זה
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {features.map((feature, i) => (
                <div
                  key={i}
                  className="flex items-start gap-2.5 p-3 bg-white rounded-xl border border-slate-200"
                >
                  <div className={`w-2 h-2 rounded-full mt-1.5 flex-shrink-0 ${c.bar}`} />
                  <span className="text-xs text-slate-700 leading-relaxed">{feature}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Skeleton preview rows */}
      <div className="space-y-3 opacity-30 pointer-events-none" aria-hidden="true">
        <div className="skeleton h-16 w-full rounded-2xl" />
        <div className="skeleton h-16 w-5/6 rounded-2xl" />
        <div className="skeleton h-16 w-4/6 rounded-2xl" />
      </div>
    </div>
  );
};
