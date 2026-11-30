import React from 'react';
import { User, UserRole, NavigationSection } from '../types';
import {
  LayoutDashboard,
  BookOpen,
  QrCode,
  MessageSquare,
  BarChart3,
  Sparkles,
  FileText,
  Bell,
  Settings,
  LogOut,
  ShieldCheck,
  GraduationCap,
  X,
  Eye,
} from 'lucide-react';

interface NavItem {
  id: NavigationSection;
  label: string;
  icon: React.ReactNode;
  roles: UserRole[] | 'all';
  badge?: number;
  stageTag?: string; // e.g. "שלב 2"
}

interface SidebarProps {
  currentUser: User;
  activeSection: NavigationSection;
  onNavigate: (section: NavigationSection) => void;
  onLogout: () => void;
  mobileOpen: boolean;
  onMobileClose: () => void;
  notificationCount?: number;
}

const NAV_ITEMS: NavItem[] = [
  {
    id: 'dashboard',
    label: 'לוח בקרה',
    icon: <LayoutDashboard className="w-5 h-5" />,
    roles: 'all',
  },
  {
    id: 'courses',
    label: 'הקורסים שלי',
    icon: <BookOpen className="w-5 h-5" />,
    roles: 'all',
  },
  {
    id: 'attendance',
    label: 'נוכחות חכמה',
    icon: <QrCode className="w-5 h-5" />,
    roles: 'all',
    stageTag: 'שלב 2',
  },
  {
    id: 'questions',
    label: 'שאלות והערות',
    icon: <MessageSquare className="w-5 h-5" />,
    roles: 'all',
    stageTag: 'שלב 3',
  },
  {
    id: 'polls',
    label: 'סקרי זמן-אמת',
    icon: <BarChart3 className="w-5 h-5" />,
    roles: 'all',
    stageTag: 'שלב 3',
  },
  {
    id: 'ai_insights',
    label: 'תובנות AI',
    icon: <Sparkles className="w-5 h-5" />,
    roles: ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'],
    stageTag: 'שלב 4',
  },
  {
    id: 'homework',
    label: 'מטלות והגשות',
    icon: <FileText className="w-5 h-5" />,
    roles: 'all',
    stageTag: 'שלב 5',
  },
];

const BOTTOM_ITEMS: NavItem[] = [
  {
    id: 'notifications',
    label: 'התראות',
    icon: <Bell className="w-5 h-5" />,
    roles: 'all',
  },
  {
    id: 'settings',
    label: 'הגדרות וניהול',
    icon: <Settings className="w-5 h-5" />,
    roles: 'all',
  },
];

const getRoleBadge = (role: UserRole) => {
  switch (role) {
    case 'project_owner':     return { label: 'מנהל פרויקט', cls: 'bg-purple-500/20 text-purple-200 border-purple-400/30' };
    case 'administrator':     return { label: 'מנהל מערכת',  cls: 'bg-red-500/20 text-red-200 border-red-400/30' };
    case 'lecturer':          return { label: 'מרצה',         cls: 'bg-blue-500/20 text-blue-200 border-blue-400/30' };
    case 'teaching_assistant':return { label: 'מתרגל',        cls: 'bg-amber-500/20 text-amber-200 border-amber-400/30' };
    case 'student':           return { label: 'סטודנט',       cls: 'bg-emerald-500/20 text-emerald-200 border-emerald-400/30' };
    default:                  return { label: role,           cls: 'bg-white/10 text-white/60 border-white/20' };
  }
};

const isVisible = (item: NavItem, role: UserRole): boolean => {
  if (item.roles === 'all') return true;
  return item.roles.includes(role);
};

const NavButton: React.FC<{
  item: NavItem;
  isActive: boolean;
  onClick: () => void;
  badge?: number;
}> = ({ item, isActive, onClick, badge }) => (
  <button
    onClick={onClick}
    className={`
      w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 group relative no-select
      ${isActive
        ? 'bg-white/15 text-white shadow-sm'
        : 'text-blue-100/70 hover:bg-white/8 hover:text-white'
      }
    `}
    aria-current={isActive ? 'page' : undefined}
  >
    {/* Active indicator bar */}
    {isActive && (
      <span className="absolute right-0 top-1/2 -translate-y-1/2 w-1 h-6 bg-white rounded-l-full" />
    )}

    <span className={`flex-shrink-0 transition-colors ${isActive ? 'text-white' : 'text-blue-200/60 group-hover:text-white'}`}>
      {item.icon}
    </span>

    <span className="flex-1 text-right leading-none">{item.label}</span>

    <div className="flex items-center gap-1.5">
      {item.stageTag && !isActive && (
        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-white/10 text-blue-200/60 leading-none">
          {item.stageTag}
        </span>
      )}
      {badge !== undefined && badge > 0 && (
        <span className="text-[10px] font-bold w-5 h-5 flex items-center justify-center rounded-full bg-red-500 text-white leading-none">
          {badge > 9 ? '9+' : badge}
        </span>
      )}
    </div>
  </button>
);

export const Sidebar: React.FC<SidebarProps> = ({
  currentUser,
  activeSection,
  onNavigate,
  onLogout,
  mobileOpen,
  onMobileClose,
  notificationCount = 0,
}) => {
  const role = currentUser.active_role;
  const roleBadge = getRoleBadge(role);

  const isSimulating =
    currentUser.is_project_owner && role !== 'project_owner';

  const sidebarContent = (
    <div
      className="flex flex-col h-full"
      style={{ background: 'linear-gradient(180deg, #003366 0%, #002244 100%)' }}
    >
      {/* ── Logo Area ───────────────────────────────────────── */}
      <div className="flex items-center gap-3 px-5 pt-6 pb-5 border-b border-white/10">
        <div className="w-10 h-10 rounded-xl bg-white/10 border border-white/20 flex items-center justify-center flex-shrink-0">
          <GraduationCap className="w-6 h-6 text-white" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-bold text-white leading-tight">אוניברסיטת אריאל</div>
          <div className="text-[11px] text-blue-200/60 leading-tight truncate">פלטפורמת הוראה</div>
        </div>
        {/* Mobile close button */}
        <button
          onClick={onMobileClose}
          className="lg:hidden mr-auto p-2.5 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-lg text-white/60 hover:text-white hover:bg-white/10 transition-colors flex-shrink-0"
          aria-label="סגור תפריט"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* ── Simulation Mode Banner ──────────────────────────── */}
      {isSimulating && (
        <div className="mx-3 mt-3 px-3 py-2 rounded-xl bg-amber-500/20 border border-amber-400/30 flex items-center gap-2">
          <Eye className="w-3.5 h-3.5 text-amber-300 flex-shrink-0" />
          <div className="min-w-0">
            <div className="text-[11px] font-bold text-amber-200 leading-tight">מצב סימולציה פעיל</div>
            <div className="text-[10px] text-amber-300/70 leading-tight truncate">רואה כ: {roleBadge.label}</div>
          </div>
        </div>
      )}

      {/* ── Main Navigation ─────────────────────────────────── */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1" aria-label="ניווט ראשי">
        {NAV_ITEMS.filter(item => isVisible(item, role)).map(item => (
          <NavButton
            key={item.id}
            item={item}
            isActive={activeSection === item.id}
            onClick={() => { onNavigate(item.id); onMobileClose(); }}
          />
        ))}

        {/* Divider */}
        <div className="border-t border-white/10 my-3" />

        {BOTTOM_ITEMS.filter(item => isVisible(item, role)).map(item => (
          <NavButton
            key={item.id}
            item={item}
            isActive={activeSection === item.id}
            onClick={() => { onNavigate(item.id); onMobileClose(); }}
            badge={item.id === 'notifications' ? notificationCount : undefined}
          />
        ))}
      </nav>

      {/* ── User Card ───────────────────────────────────────── */}
      <div className="border-t border-white/10 p-4 space-y-3">
        {/* Identity + role */}
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-xl bg-white/10 border border-white/20 flex items-center justify-center flex-shrink-0 text-sm font-bold text-white">
            {currentUser.full_name.charAt(0)}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-sm font-bold text-white leading-tight truncate">
                {currentUser.full_name}
              </span>
              {currentUser.is_project_owner && (
                <ShieldCheck className="w-3.5 h-3.5 text-purple-300 flex-shrink-0" />
              )}
            </div>
            <span className={`inline-flex text-[10px] font-semibold px-1.5 py-0.5 rounded border mt-0.5 ${roleBadge.cls}`}>
              {roleBadge.label}
            </span>
            {currentUser.is_synthetic_demo && (
              <span className="inline-flex text-[10px] font-semibold px-1.5 py-0.5 rounded border mt-0.5 mr-1 bg-amber-500/20 text-amber-200 border-amber-400/30">
                דמו סינתטי
              </span>
            )}
          </div>
        </div>

        {/* Logout */}
        <button
          onClick={onLogout}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 min-h-[44px] rounded-xl text-blue-200/70 hover:text-white hover:bg-white/8 transition-colors text-xs font-medium"
        >
          <LogOut className="w-4 h-4" />
          <span>התנתק / החלף משתמש</span>
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar — fixed on the right (RTL) */}
      <aside
        className="hidden lg:flex flex-col flex-shrink-0 w-sidebar h-screen sticky top-0 overflow-hidden shadow-sidebar"
        aria-label="תפריט צד"
      >
        {sidebarContent}
      </aside>

      {/* Mobile overlay + drawer */}
      {mobileOpen && (
        <>
          {/* Backdrop */}
          <div
            className="fixed inset-0 bg-black/50 z-40 lg:hidden"
            onClick={onMobileClose}
            aria-hidden="true"
          />
          {/* Drawer */}
          <aside
            className="fixed top-0 right-0 h-full w-72 z-50 lg:hidden animate-slide-in-right flex flex-col overflow-hidden shadow-sidebar"
            aria-label="תפריט צד נייד"
          >
            {sidebarContent}
          </aside>
        </>
      )}
    </>
  );
};
