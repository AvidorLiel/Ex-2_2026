import React from 'react';
import { UserRole } from '../types';
import { ShieldAlert, User, BookOpen, Users, Settings } from 'lucide-react';

interface RoleSwitcherBarProps {
  activeRole: UserRole;
  onSwitchRole: (targetRole: UserRole) => void;
  isProjectOwner: boolean;
}

export const RoleSwitcherBar: React.FC<RoleSwitcherBarProps> = ({
  activeRole,
  onSwitchRole,
  isProjectOwner,
}) => {
  if (!isProjectOwner) return null;

  const roles: { role: UserRole; label: string; icon: React.ReactNode }[] = [
    { role: 'project_owner', label: '👑 מנהל פרויקט', icon: <ShieldAlert className="w-3.5 h-3.5" /> },
    { role: 'lecturer', label: '👨‍🏫 מרצה', icon: <BookOpen className="w-3.5 h-3.5" /> },
    { role: 'teaching_assistant', label: '🧑‍💻 מתרגל', icon: <Users className="w-3.5 h-3.5" /> },
    { role: 'student', label: '🎓 סטודנט', icon: <User className="w-3.5 h-3.5" /> },
    { role: 'administrator', label: '⚙️ מנהל מערכת', icon: <Settings className="w-3.5 h-3.5" /> },
  ];

  return (
    <div className="bg-gradient-to-r from-purple-900 via-indigo-900 to-slate-900 text-white px-4 py-2 text-xs shadow-inner">
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="flex h-2 w-2 relative">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-purple-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-purple-500"></span>
          </span>
          <span className="font-bold text-purple-200">כלי בדיקה למנהלי פרויקט (Sagi & Liel):</span>
          <span className="text-slate-300">החלף תצוגה כדי לבדוק את חווית המשתמש בכל תפקיד</span>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          {roles.map((r) => {
            const isActive = activeRole === r.role;
            return (
              <button
                key={r.role}
                onClick={() => onSwitchRole(r.role)}
                className={`flex items-center gap-1 px-2.5 py-1 rounded-md font-medium transition-all ${
                  isActive
                    ? 'bg-purple-600 text-white shadow-sm ring-2 ring-purple-300 font-bold'
                    : 'bg-white/10 text-slate-200 hover:bg-white/20'
                }`}
              >
                {r.icon}
                <span>{r.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
