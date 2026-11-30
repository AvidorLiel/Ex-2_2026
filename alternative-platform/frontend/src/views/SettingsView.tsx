import React, { useState } from 'react';
import { User, UserRole } from '../types';
import { NavigationSection } from '../types';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { api, ApiError } from '../services/api';
import {
  Settings,
  ShieldCheck,
  Database,
  Server,
  Cpu,
  CheckCircle,
  Lock,
  User as UserIcon,
  Eye,
  BookOpen,
  Users,
  UserCheck,
} from 'lucide-react';

interface SettingsViewProps {
  currentUser: User;
  onNavigate: (section: NavigationSection) => void;
  onSwitchRole: (role: UserRole) => void;
}

const SIM_ROLES: { role: UserRole; label: string; icon: React.ReactNode; color: string }[] = [
  { role: 'student',           label: 'סטודנט',      icon: <BookOpen className="w-4 h-4" />,  color: 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100' },
  { role: 'lecturer',          label: 'מרצה',         icon: <UserCheck className="w-4 h-4" />, color: 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100' },
  { role: 'teaching_assistant',label: 'מתרגל',        icon: <Users className="w-4 h-4" />,     color: 'bg-amber-50 text-amber-700 border-amber-200 hover:bg-amber-100' },
  { role: 'administrator',     label: 'מנהל מערכת',  icon: <Settings className="w-4 h-4" />,  color: 'bg-red-50 text-red-700 border-red-200 hover:bg-red-100' },
  { role: 'project_owner',     label: 'מנהל פרויקט', icon: <ShieldCheck className="w-4 h-4" />, color: 'bg-purple-50 text-purple-700 border-purple-200 hover:bg-purple-100' },
];

export const SettingsView: React.FC<SettingsViewProps> = ({
  currentUser,
  onNavigate,
  onSwitchRole,
}) => {
  const isProjectOwner = currentUser.is_project_owner;
  const isSimulating = isProjectOwner && currentUser.active_role !== 'project_owner';
  const canResetDemo = ['project_owner', 'administrator'].includes(currentUser.active_role);

  const [resetConfirm, setResetConfirm] = useState('');
  const [resetting, setResetting] = useState(false);
  const [resetResult, setResetResult] = useState<{ ok: boolean; msg: string } | null>(null);

  const handleResetDemo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (resetConfirm !== 'RESET_DEMO_DATA') return;
    setResetting(true);
    setResetResult(null);
    try {
      const res = await api.resetDemoData(resetConfirm);
      setResetConfirm('');
      setResetResult({
        ok: true,
        msg: `אופסו בהצלחה ${res.deleted_demo_users} חשבונות דמו סינתטיים. כל נתוני הסטודנטים האמיתיים והחשבונות הקבועים נשמרו במלואם.`,
      });
    } catch (err: any) {
      setResetResult({
        ok: false,
        msg: err instanceof ApiError ? err.message : 'שגיאה באיפוס נתוני הדמו',
      });
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="animate-fade-in space-y-6">
      <Breadcrumbs items={[{ label: 'הגדרות וניהול' }]} onNavigate={onNavigate} />

      {/* Page Header */}
      <div className="flex items-center gap-4">
        <div className="w-12 h-12 rounded-2xl bg-slate-100 text-slate-600 flex items-center justify-center ring-4 ring-slate-200">
          <Settings className="w-6 h-6" />
        </div>
        <div>
          <h1 className="text-2xl font-bold font-display text-slate-900">הגדרות וניהול</h1>
          <p className="text-sm text-slate-500">פרופיל משתמש, מידע מערכת ורשאות</p>
        </div>
      </div>

      {/* ── User Profile Card ───────────────────────── */}
      <div className="bg-white rounded-3xl border border-slate-200 shadow-card p-6 space-y-4">
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2 pb-2 border-b border-slate-100">
          <UserIcon className="w-4 h-4 text-slate-500" />
          פרופיל משתמש
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="bg-slate-50 rounded-2xl p-4 border border-slate-200">
            <p className="text-xs font-semibold text-slate-500 mb-1">שם מלא</p>
            <p className="text-sm font-bold text-slate-900">{currentUser.full_name}</p>
          </div>
          <div className="bg-slate-50 rounded-2xl p-4 border border-slate-200">
            <p className="text-xs font-semibold text-slate-500 mb-1">כתובת מייל</p>
            <p className="text-sm font-mono text-slate-800 break-all">{currentUser.email}</p>
          </div>
          {currentUser.university_id && (
            <div className="bg-slate-50 rounded-2xl p-4 border border-slate-200">
              <p className="text-xs font-semibold text-slate-500 mb-1">מספר ת.ז. / ID אוניברסיטאי</p>
              <p className="text-sm font-mono text-slate-800"><bdi>{currentUser.university_id}</bdi></p>
            </div>
          )}
          <div className="bg-slate-50 rounded-2xl p-4 border border-slate-200">
            <p className="text-xs font-semibold text-slate-500 mb-1">תפקיד פעיל</p>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-sm font-bold text-slate-900">{currentUser.active_role}</span>
              {isSimulating && (
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200 flex items-center gap-1">
                  <Eye className="w-3 h-3" /> סימולציה
                </span>
              )}
            </div>
          </div>
        </div>
        {isProjectOwner && (
          <div className="flex items-center gap-2 px-4 py-3 rounded-xl bg-purple-50 border border-purple-200 text-purple-800 text-xs font-semibold">
            <ShieldCheck className="w-4 h-4 text-purple-600" />
            חשבון זה מאומת כ-Project Owner עם גישת על לכל מערכת
          </div>
        )}
      </div>

      {/* ── Project Owner Section ────────────────────── */}
      {isProjectOwner && (
        <>
          {/* Authorized Owners */}
          <div className="bg-white rounded-3xl border border-slate-200 shadow-card p-6 space-y-4">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2 pb-2 border-b border-slate-100">
              <Lock className="w-4 h-4 text-purple-600" />
              רשימת Project Owners מאושרים <span className="text-xs font-normal text-slate-400">(Server-Side Allowlist)</span>
            </h2>
            <p className="text-xs text-slate-500">
              כתובות אלו מאומתות ברמת השרת בלבד ומקבלות הרשאות על ללא תלות ב-Frontend:
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {[
                { name: 'שגיא עזוז', nameEn: 'Sagi Azuz',    email: 'sagi_yos.azuz@msmail.ariel.ac.il',   tag: 'Owner 1' },
                { name: 'ליאל אבידור', nameEn: 'Liel Avidor', email: 'liel.avidor@msmail.ariel.ac.il',     tag: 'Owner 2' },
              ].map(owner => (
                <div
                  key={owner.email}
                  className="bg-purple-50/70 border border-purple-200 rounded-2xl p-4 flex items-center justify-between gap-3"
                >
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-bold text-slate-900 text-sm">{owner.name}</h3>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-purple-200 text-purple-800 font-bold">
                        {owner.tag}
                      </span>
                    </div>
                    <p className="text-xs font-mono text-purple-900 mt-1 break-all">
                      <bdi>{owner.email}</bdi>
                    </p>
                  </div>
                  <CheckCircle className="w-5 h-5 text-purple-600 flex-shrink-0" />
                </div>
              ))}
            </div>
          </div>

          {/* Role Simulation Panel */}
          <div className="bg-white rounded-3xl border border-slate-200 shadow-card p-6 space-y-4">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2 pb-2 border-b border-slate-100">
              <Eye className="w-4 h-4 text-amber-600" />
              סימולציית תפקידים <span className="text-xs font-normal text-slate-400">(כלי בדיקה — Project Owners בלבד)</span>
            </h2>
            <p className="text-xs text-slate-500 leading-relaxed">
              מאפשר לראות את הממשק מנקודת מבטו של כל תפקיד. זהות ה-Project Owner נשמרת בשרת ואינה מושפעת.
              מצב סימולציה מסומן בגבול צהוב בראש העמוד.
            </p>

            {isSimulating && (
              <div className="flex items-center gap-2 px-4 py-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs font-semibold">
                <Eye className="w-4 h-4 text-amber-600" />
                מצב סימולציה פעיל עכשיו — רואה כ: <bdi className="font-mono">{currentUser.active_role}</bdi>
              </div>
            )}

            <div className="flex flex-wrap gap-2 pt-1">
              {SIM_ROLES.map(r => (
                <button
                  key={r.role}
                  onClick={() => onSwitchRole(r.role)}
                  className={`flex items-center gap-2 px-3 py-2 rounded-xl border text-xs font-semibold transition-colors ${r.color} ${
                    currentUser.active_role === r.role
                      ? 'ring-2 ring-offset-1 ring-current font-bold shadow-sm'
                      : ''
                  }`}
                >
                  {r.icon}
                  {r.label}
                  {currentUser.active_role === r.role && (
                    <span className="text-[10px] opacity-70">(פעיל)</span>
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* Infrastructure Status */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
                  <Database className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="font-bold text-slate-900 text-sm">PostgreSQL 16</h4>
                  <p className="text-xs text-slate-500">מסד נתונים</p>
                </div>
                <span className="mr-auto w-2 h-2 rounded-full bg-emerald-500 animate-pulse-dot" />
              </div>
              <div className="text-xs text-slate-600 space-y-1.5 pt-1 border-t border-slate-100">
                <div className="flex justify-between"><span>מזהים:</span><span className="font-mono font-bold text-blue-700">UUID PKs</span></div>
                <div className="flex justify-between"><span>Migration:</span><span className="font-semibold text-emerald-600">Alembic (001 head)</span></div>
                <div className="flex justify-between"><span>חלוקת תרגולים:</span><span className="font-semibold text-indigo-600">Half-Open Intervals</span></div>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-indigo-50 text-indigo-600">
                  <Server className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="font-bold text-slate-900 text-sm"><bdi>FastAPI + Redis 7</bdi></h4>
                  <p className="text-xs text-slate-500">שרת ותור משימות</p>
                </div>
                <span className="mr-auto w-2 h-2 rounded-full bg-emerald-500 animate-pulse-dot" />
              </div>
              <div className="text-xs text-slate-600 space-y-1.5 pt-1 border-t border-slate-100">
                <div className="flex justify-between"><span>סביבה:</span><span className="font-mono text-slate-800">Docker Compose</span></div>
                <div className="flex justify-between"><span>תור:</span><span className="font-semibold text-emerald-600">Redis Worker</span></div>
                <div className="flex justify-between"><span>אחסון:</span><span className="font-semibold text-amber-600">MinIO (S3)</span></div>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-purple-50 text-purple-600">
                  <Cpu className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="font-bold text-slate-900 text-sm">שכבת AI</h4>
                  <p className="text-xs text-slate-500">מודל מקומי חינמי</p>
                </div>
                <span className="mr-auto w-2 h-2 rounded-full bg-amber-400 animate-pulse-dot" />
              </div>
              <div className="text-xs text-slate-600 space-y-1.5 pt-1 border-t border-slate-100">
                <div className="flex justify-between"><span>ספק:</span><span className="font-bold text-purple-700">Mock Provider</span></div>
                <div className="flex justify-between"><span>עלות:</span><span className="font-bold text-emerald-600">\$0 (ללא מפתח)</span></div>
                <div className="flex justify-between"><span>עתיד:</span><span className="text-slate-500">Gemini / Ollama</span></div>
              </div>
            </div>
          </div>

          {/* Safe Synthetic Demo Reset (Owners / Admins only) */}
          {canResetDemo && (
            <form
              onSubmit={handleResetDemo}
              className="bg-white rounded-2xl border border-amber-200 shadow-card p-5 space-y-3"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-900">איפוס נתוני דמו סינתטיים</h3>
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                  דמו בלבד
                </span>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                מוחק אך ורק משתמשי &quot;סטודנט דמו סינתטי&quot; ופעילותם. לעולם אינו מוחק או משנה נתונים של סטודנטים אמיתיים או חשבונות קבועים.
              </p>
              {resetResult && (
                <div
                  className={`p-3 rounded-xl text-xs border ${
                    resetResult.ok
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                      : 'bg-rose-50 border-rose-200 text-rose-800'
                  }`}
                >
                  {resetResult.msg}
                </div>
              )}
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={resetConfirm}
                  onChange={(e) => setResetConfirm(e.target.value)}
                  placeholder='הקלד RESET_DEMO_DATA לאישור'
                  dir="ltr"
                  className="flex-1 px-3 py-2 text-xs font-mono border border-slate-200 rounded-xl bg-slate-50"
                />
                <button
                  type="submit"
                  disabled={resetting || resetConfirm !== 'RESET_DEMO_DATA'}
                  className="px-4 py-2.5 min-h-[44px] bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold rounded-xl disabled:opacity-50"
                >
                  {resetting ? 'מאפס...' : 'נקה משתמשי דמו סינתטיים'}
                </button>
              </div>
            </form>
          )}

          {/* Data Privacy Notice */}
          <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-5 flex items-start gap-3 text-sm text-emerald-900">
            <CheckCircle className="w-5 h-5 text-emerald-600 flex-shrink-0 mt-0.5" />
            <div>
              <div className="font-bold mb-1">מדיניות פרטיות ובידוד נתונים</div>
              <p className="text-xs leading-relaxed text-emerald-800">
                הפלטפורמה פועלת במצב פיתוח עם <strong>100% נתוני הדגמה סינתטיים</strong>.
                נתוני הסטודנטים האמיתיים מבודדים לחלוטין ואינם נגישים.
                טיפול בנתוני CSV אמיתיים ייעשה בשלב 5 בלבד ורק לאחר אישור מפורש.
              </p>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
