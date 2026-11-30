import React from 'react';
import { User, UserRole } from '../types';
import { GraduationCap, ShieldCheck, LogOut, Sparkles } from 'lucide-react';

interface NavbarProps {
  currentUser: User | null;
  onLogout: () => void;
  activeTab: string;
  setActiveTab: (tab: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentUser,
  onLogout,
  activeTab,
  setActiveTab,
}) => {
  const getRoleBadge = (role: UserRole) => {
    switch (role) {
      case 'project_owner':
        return { label: 'מנהל פרויקט (Superuser)', bg: 'bg-purple-100 text-purple-800 border-purple-200' };
      case 'administrator':
        return { label: 'מנהל מערכת', bg: 'bg-red-100 text-red-800 border-red-200' };
      case 'lecturer':
        return { label: 'מרצה', bg: 'bg-blue-100 text-blue-800 border-blue-200' };
      case 'teaching_assistant':
        return { label: 'מתרגל / עוזר הוראה', bg: 'bg-amber-100 text-amber-800 border-amber-200' };
      case 'student':
        return { label: 'סטודנט', bg: 'bg-emerald-100 text-emerald-800 border-emerald-200' };
      default:
        return { label: role, bg: 'bg-slate-100 text-slate-800 border-slate-200' };
    }
  };

  const badge = currentUser ? getRoleBadge(currentUser.active_role) : null;

  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-40 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo & Platform Name */}
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-700 to-indigo-800 flex items-center justify-center text-white shadow-md">
              <GraduationCap className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-lg text-slate-900 tracking-tight">אוניברסיטת אריאל</span>
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-100">
                  פלטפורמת הוראה
                </span>
              </div>
              <p className="text-xs text-slate-500">Introduction to Software Engineering (Ex2)</p>
            </div>
          </div>

          {/* Navigation Links */}
          <nav className="hidden md:flex items-center gap-1">
            <button
              onClick={() => setActiveTab('dashboard')}
              className={`px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                activeTab === 'dashboard'
                  ? 'bg-blue-50 text-blue-700 font-semibold'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              לוח בקרה
            </button>
            <button
              onClick={() => setActiveTab('courses')}
              className={`px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                activeTab === 'courses'
                  ? 'bg-blue-50 text-blue-700 font-semibold'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              קורסים ושיעורים
            </button>
            {currentUser?.is_project_owner && (
              <button
                onClick={() => setActiveTab('project_owner')}
                className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  activeTab === 'project_owner'
                    ? 'bg-purple-50 text-purple-700 font-semibold border border-purple-200'
                    : 'text-purple-700 hover:bg-purple-50'
                }`}
              >
                <Sparkles className="w-4 h-4 text-purple-600" />
                מרכז ניהול פרויקט
              </button>
            )}
          </nav>

          {/* User Profile / Status */}
          <div className="flex items-center gap-3">
            {currentUser && (
              <div className="flex items-center gap-3 bg-slate-50 px-3 py-1.5 rounded-xl border border-slate-200">
                <div className="text-left">
                  <div className="text-xs font-bold text-slate-900 flex items-center gap-1">
                    {currentUser.full_name}
                    {currentUser.is_project_owner && (
                      <span title="Project Owner">
                        <ShieldCheck className="w-3.5 h-3.5 text-purple-600" />
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-500">{currentUser.email}</div>
                </div>
                {badge && (
                  <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-md border ${badge.bg}`}>
                    {badge.label}
                  </span>
                )}
              </div>
            )}
            <button
              onClick={onLogout}
              className="p-2 text-slate-500 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors"
              title="החלף משתמש / התנתק"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </header>
  );
};
