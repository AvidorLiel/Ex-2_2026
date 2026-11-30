import React from 'react';
import { User, NavigationSection, UserRole } from '../types';
import { Menu, Bell, ShieldCheck, Eye } from 'lucide-react';

interface AppHeaderProps {
  currentUser: User | null;
  activeSection: NavigationSection;
  onMenuOpen: () => void;
  onNavigate: (section: NavigationSection) => void;
  notificationCount?: number;
  onSwitchRole?: (role: UserRole) => void;
}

const SECTION_TITLES: Record<NavigationSection, string> = {
  dashboard:        'לוח בקרה',
  courses:          'הקורסים שלי',
  course_workspace: 'סביבת קורס',
  lesson_workspace: 'סביבת שיעור',
  attendance:       'נוכחות חכמה',
  questions:        'שאלות והערות',
  polls:            'סקרי זמן-אמת',
  ai_insights:      'תובנות AI',
  homework:         'מטלות והגשות',
  notifications:    'התראות',
  settings:         'הגדרות וניהול',
};

export const AppHeader: React.FC<AppHeaderProps> = ({
  currentUser,
  activeSection,
  onMenuOpen,
  onNavigate,
  notificationCount = 0,
}) => {
  const isSimulating =
    currentUser?.is_project_owner && currentUser.active_role !== 'project_owner';

  return (
    <header
      className="sticky top-0 z-30 bg-white border-b border-slate-200 flex-shrink-0"
      style={{ boxShadow: '0 1px 0 #e2e8f0, 0 2px 8px rgba(0,0,0,0.04)' }}
    >
      {/* Simulation mode indicator bar */}
      {isSimulating && (
        <div className="w-full bg-amber-500 h-0.5" />
      )}

      <div className="flex items-center h-16 px-4 sm:px-6 gap-3">
        {/* Hamburger (mobile only) */}
        <button
          onClick={onMenuOpen}
          className="lg:hidden p-2.5 -mr-1 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-xl text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          aria-label="פתח תפריט"
        >
          <Menu className="w-5 h-5" />
        </button>

        {/* Current section title */}
        <div className="flex-1 min-w-0">
          <h1 className="text-lg font-bold font-display text-slate-900 leading-tight truncate">
            {SECTION_TITLES[activeSection]}
          </h1>
          {isSimulating && currentUser && (
            <div className="flex items-center gap-1.5 text-[11px] text-amber-600 font-semibold">
              <Eye className="w-3 h-3" />
              <span>
                מצב סימולציה — רואה כ:{' '}
                <bdi className="font-bold">{currentUser.active_role}</bdi>
                {' '}| זהות אמיתית: {currentUser.full_name}
              </span>
            </div>
          )}
        </div>

        {/* Right side actions */}
        <div className="flex items-center gap-2">
          {currentUser?.is_synthetic_demo && (
            <div className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold whitespace-nowrap">
              דמו סינתטי
            </div>
          )}
          {/* Project Owner badge (desktop) */}
          {currentUser?.is_project_owner && (
            <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-purple-50 border border-purple-200 text-purple-800 text-xs font-semibold">
              <ShieldCheck className="w-3.5 h-3.5 text-purple-600" />
              <span className="hidden md:inline">Project Owner</span>
            </div>
          )}

          {/* Notifications bell */}
          {currentUser && (
            <button
              onClick={() => onNavigate('notifications')}
              className="relative p-2.5 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors"
              aria-label={`התראות${notificationCount > 0 ? ` (${notificationCount})` : ''}`}
            >
              <Bell className="w-5 h-5" />
              {notificationCount > 0 && (
                <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-red-500 rounded-full" />
              )}
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
