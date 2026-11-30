import React from 'react';

interface StatCardProps {
  label: string;
  value: React.ReactNode;
  icon: React.ReactNode;
  color?: 'blue' | 'indigo' | 'emerald' | 'amber' | 'purple' | 'red' | 'slate';
  /** If true, renders a "not yet available" state */
  comingSoon?: boolean;
  comingSoonLabel?: string;
  /** Small descriptive text below the value */
  hint?: string;
}

const colorMap = {
  blue:    { icon: 'bg-blue-50 text-blue-600',    value: 'text-blue-700' },
  indigo:  { icon: 'bg-indigo-50 text-indigo-600', value: 'text-indigo-700' },
  emerald: { icon: 'bg-emerald-50 text-emerald-600', value: 'text-emerald-700' },
  amber:   { icon: 'bg-amber-50 text-amber-600',  value: 'text-amber-700' },
  purple:  { icon: 'bg-purple-50 text-purple-600', value: 'text-purple-700' },
  red:     { icon: 'bg-red-50 text-red-600',      value: 'text-red-700' },
  slate:   { icon: 'bg-slate-100 text-slate-500', value: 'text-slate-700' },
};

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  icon,
  color = 'blue',
  comingSoon = false,
  comingSoonLabel = 'בקרוב',
  hint,
}) => {
  const colors = colorMap[color];

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 flex items-center justify-between gap-4 hover:shadow-card-hover transition-shadow duration-200">
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1 truncate">
          {label}
        </p>
        {comingSoon ? (
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-300">—</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 border border-slate-200 whitespace-nowrap">
              {comingSoonLabel}
            </span>
          </div>
        ) : (
          <h3 className={`text-2xl font-bold font-display ${colors.value}`}>
            {value}
          </h3>
        )}
        {hint && (
          <p className="text-[11px] text-slate-400 mt-1">{hint}</p>
        )}
      </div>
      <div className={`w-12 h-12 rounded-xl flex items-center justify-center flex-shrink-0 ${colors.icon}`}>
        {icon}
      </div>
    </div>
  );
};
