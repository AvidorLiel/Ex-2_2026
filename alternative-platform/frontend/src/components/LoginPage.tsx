import React, { useState } from 'react';
import { GraduationCap, ShieldCheck, Loader2, AlertCircle, UserPlus } from 'lucide-react';

interface LoginPageProps {
  isLoading: boolean;
  errorMessage: string | null;
  onDemoLogin: (roleType: string) => void;
  onDemoStudentLogin: (displayName: string) => void;
}

const ACCOUNTS = [
  {
    roleType: 'project_owner_sagi',
    name: 'שגיא עזוז',
    nameLabel: 'Project Owner',
    email: 'sagi_yos.azuz@msmail.ariel.ac.il',
    badge: 'מנהל על',
    variant: 'owner' as const,
  },
  {
    roleType: 'project_owner_liel',
    name: 'ליאל אבידור',
    nameLabel: 'Project Owner',
    email: 'liel.avidor@msmail.ariel.ac.il',
    badge: 'מנהל על',
    variant: 'owner' as const,
  },
  {
    roleType: 'lecturer',
    name: "פרופ' אברהם כהן",
    nameLabel: 'מרצה הקורס',
    email: 'lecturer.demo@ariel.ac.il',
    badge: 'מרצה',
    variant: 'staff' as const,
    badgeColor: 'bg-blue-100 text-blue-800',
  },
  {
    roleType: 'ta',
    name: 'דניאל לוי',
    nameLabel: 'עוזר הוראה / מתרגל',
    email: 'ta.demo@ariel.ac.il',
    badge: 'מתרגל',
    variant: 'staff' as const,
    badgeColor: 'bg-amber-100 text-amber-800',
  },
  {
    roleType: 'student',
    name: 'נועם ישראלי',
    nameLabel: 'סטודנט רשום',
    email: 'student.demo@msmail.ariel.ac.il',
    badge: 'סטודנט',
    variant: 'staff' as const,
    badgeColor: 'bg-emerald-100 text-emerald-800',
  },
];

export const LoginPage: React.FC<LoginPageProps> = ({
  isLoading,
  errorMessage,
  onDemoLogin,
  onDemoStudentLogin,
}) => {
  const [demoStudentName, setDemoStudentName] = useState('');

  const handleDemoStudentSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = demoStudentName.trim();
    if (trimmed.length < 2) return;
    onDemoStudentLogin(trimmed);
  };

  return (
    <div
      className="relative min-h-screen overflow-hidden flex items-center justify-center p-3 sm:p-4"
      style={{ background: 'linear-gradient(135deg, #003366 0%, #001a40 60%, #0d2a5c 100%)' }}
    >
      {/* Decorative blobs */}
      <div className="absolute top-20 right-20 w-96 h-96 bg-blue-400/5 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-20 left-20 w-80 h-80 bg-indigo-400/5 rounded-full blur-3xl pointer-events-none" />

      <div className="relative w-full max-w-md">
        {/* Card */}
        <div className="bg-white rounded-3xl shadow-2xl overflow-hidden border border-white/10">
          {/* Header */}
          <div
            className="px-8 pt-8 pb-7 text-center"
            style={{ background: 'linear-gradient(135deg, #003366 0%, #002244 100%)' }}
          >
            <div className="w-16 h-16 rounded-2xl bg-white/10 border border-white/20 flex items-center justify-center mx-auto mb-4">
              <GraduationCap className="w-9 h-9 text-white" />
            </div>
            <h1 className="text-xl font-black font-display text-white leading-tight">
              פלטפורמת הוראה ולמידה
            </h1>
            <p className="text-blue-200 text-sm mt-1">
              אוניברסיטת אריאל
              {' '}·{' '}
              <bdi>Introduction to Software Engineering</bdi>
            </p>
            <p className="text-blue-300/70 text-xs mt-1">
              סמסטר א׳ תשפ״ז <bdi>(2026-A)</bdi>
            </p>
          </div>

          {/* Body */}
          <div className="px-8 py-6 space-y-4">
            {/* Error */}
            {errorMessage && (
              <div className="flex items-start gap-2.5 p-4 bg-red-50 border border-red-200 rounded-2xl text-sm text-red-800 animate-fade-in">
                <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                <span>{errorMessage}</span>
              </div>
            )}

            <p className="text-xs font-bold text-slate-500 uppercase tracking-wider text-right">
              בחר חשבון להתחברות — חיבור ישיר ל-Backend API:
            </p>

            {/* Owner accounts */}
            {ACCOUNTS.filter(a => a.variant === 'owner').map(account => (
              <button
                key={account.roleType}
                disabled={isLoading}
                onClick={() => onDemoLogin(account.roleType)}
                className="w-full flex items-center justify-between gap-2 p-3.5 sm:p-4 rounded-2xl border border-purple-200 bg-purple-50 hover:bg-purple-100 transition-all duration-150 disabled:opacity-50 group text-right"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-bold text-purple-950 flex flex-wrap items-center gap-1.5">
                    <span>{account.name}</span>
                    <ShieldCheck className="w-4 h-4 text-purple-600 flex-shrink-0" />
                    <span className="text-[11px] font-semibold text-purple-600 whitespace-nowrap">
                      (<bdi>{account.nameLabel}</bdi>)
                    </span>
                  </div>
                  <div className="text-xs text-purple-700 mt-0.5 font-mono truncate">
                    <bdi>{account.email}</bdi>
                  </div>
                </div>
                <span className="flex-shrink-0 text-xs font-bold px-2.5 py-1 rounded-lg bg-purple-200 text-purple-900 whitespace-nowrap">
                  {account.badge}
                </span>
              </button>
            ))}

            {/* Synthetic Demo Student Session */}
            <form
              onSubmit={handleDemoStudentSubmit}
              className="p-3.5 sm:p-4 rounded-2xl border border-emerald-200 bg-emerald-50/70 space-y-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-emerald-900 flex items-center gap-1.5">
                  <UserPlus className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                  כניסת סטודנט דמו (סינתטי מבודד)
                </span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-200/80 text-emerald-900">
                  דמו
                </span>
              </div>
              <p className="text-[11px] text-emerald-800/90 leading-relaxed">
                יוצר זהות סטודנט סינתטית חדשה עם הרשאות סטודנט רגילות — ללא שינוי נתונים אמיתיים.
              </p>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={demoStudentName}
                  onChange={(e) => setDemoStudentName(e.target.value)}
                  placeholder="שם לתצוגה (למשל: דנה - בדיקת מובייל)"
                  minLength={2}
                  maxLength={60}
                  className="flex-1 min-w-0 px-3 py-2.5 text-sm bg-white border border-emerald-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
                <button
                  type="submit"
                  disabled={isLoading || demoStudentName.trim().length < 2}
                  className="px-4 py-2.5 min-h-[44px] bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl transition-colors disabled:opacity-50 whitespace-nowrap"
                >
                  התחל כסטודנט דמו
                </button>
              </div>
            </form>

            {/* Divider */}
            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-slate-200" />
              </div>
              <div className="relative flex justify-center">
                <span className="bg-white px-3 text-xs text-slate-400 font-medium">
                  חשבונות הדגמה
                </span>
              </div>
            </div>

            {/* Staff + student accounts */}
            <div className="space-y-2">
              {ACCOUNTS.filter(a => a.variant === 'staff').map(account => (
                <button
                  key={account.roleType}
                  disabled={isLoading}
                  onClick={() => onDemoLogin(account.roleType)}
                  className="w-full flex items-center justify-between p-3.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 transition-all duration-150 disabled:opacity-50 text-right"
                >
                  <div className="min-w-0">
                    <div className="text-sm font-bold text-slate-900">{account.name}</div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {account.nameLabel}{' '}
                      <bdi className="font-mono text-slate-400">({account.email})</bdi>
                    </div>
                  </div>
                  <span className={`flex-shrink-0 mr-3 text-xs font-semibold px-2.5 py-1 rounded-lg ${account.badgeColor}`}>
                    {account.badge}
                  </span>
                </button>
              ))}
            </div>

            {/* Loading */}
            {isLoading && (
              <div className="flex items-center justify-center gap-2 text-sm text-slate-600 font-semibold py-2">
                <Loader2 className="w-4 h-4 animate-spin text-ariel-accent" />
                מתחבר לשרת ומאמת פרטים...
              </div>
            )}
          </div>

          {/* Footer */}
          <div className="px-8 pb-6 text-center text-xs text-slate-400 border-t border-slate-100 pt-4">
            פותח על ידי שגיא עזוז וליאל אבידור • אוניברסיטת אריאל
          </div>
        </div>
      </div>
    </div>
  );
};
