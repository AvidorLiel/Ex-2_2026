import React from 'react';
import { User, UserRole } from '../types';
import { ShieldCheck, Sparkles, Database, Server, Lock, Cpu, CheckCircle } from 'lucide-react';

interface ProjectOwnerViewProps {
  currentUser: User;
  onSwitchRole: (targetRole: UserRole) => void;
}

export const ProjectOwnerView: React.FC<ProjectOwnerViewProps> = ({
  currentUser,
  onSwitchRole,
}) => {
  return (
    <div className="space-y-6">
      {/* Superuser Banner */}
      <div className="bg-gradient-to-br from-purple-900 via-indigo-950 to-slate-900 rounded-3xl p-8 text-white shadow-xl relative overflow-hidden border border-purple-500/20">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-purple-500/20 text-purple-200 text-xs font-bold mb-3 border border-purple-400/30">
              <ShieldCheck className="w-4 h-4 text-purple-400" />
              <span>מרכז בקרה ראשי לבעלי הפרויקט (Project Owners) • מחובר כעת: {currentUser.full_name}</span>
            </div>
            <h1 className="text-3xl font-black tracking-tight mb-2">
              הרשאות על וניהול מערכת
            </h1>
            <p className="text-purple-200/90 text-sm max-w-2xl leading-relaxed">
              מסך זה מיועד אך ורק לשגיא עזוז וליאל אבידור. הוא מאפשר פיקוח גלובלי, החלפת תפקידים לצורכי בדיקה, ניטור מסד הנתונים ובדיקת מודולי ה-AI.
            </p>
            <div className="flex items-center gap-2 mt-4 pt-2 border-t border-purple-500/30">
              <span className="text-xs font-semibold text-purple-200">מעבר מהיר לבדיקת תפקיד:</span>
              <button onClick={() => onSwitchRole('student')} className="px-2.5 py-1 bg-white/10 hover:bg-white/20 rounded text-xs">סטודנט</button>
              <button onClick={() => onSwitchRole('lecturer')} className="px-2.5 py-1 bg-white/10 hover:bg-white/20 rounded text-xs">מרצה</button>
              <button onClick={() => onSwitchRole('teaching_assistant')} className="px-2.5 py-1 bg-white/10 hover:bg-white/20 rounded text-xs">מתרגל</button>
              <button onClick={() => onSwitchRole('administrator')} className="px-2.5 py-1 bg-white/10 hover:bg-white/20 rounded text-xs">מנהל</button>
            </div>
          </div>
          <div className="hidden sm:flex p-4 rounded-2xl bg-white/5 border border-white/10 text-purple-300">
            <Sparkles className="w-8 h-8" />
          </div>
        </div>
      </div>

      {/* Verified Project Owners Card */}
      <div className="bg-white rounded-3xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
          <Lock className="w-5 h-5 text-purple-600" />
          רשימת מנהלי הפרויקט המורשים (Server-Side Allowlist)
        </h2>
        <p className="text-xs text-slate-500">
          כתובות המייל הבאות מאומתות ברמת השרת בלבד ומקבלות הרשאות על גלובליות ללא תלות בערכים מה-Frontend:
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
          <div className="bg-purple-50/70 border border-purple-200 rounded-2xl p-4 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-slate-900 text-sm">שגיא עזוז (Sagi Azuz)</h3>
                <span className="text-[11px] px-2 py-0.5 rounded bg-purple-200 text-purple-800 font-bold">Owner 1</span>
              </div>
              <p className="text-xs font-mono text-purple-900 mt-1">sagi_yos.azuz@msmail.ariel.ac.il</p>
            </div>
            <CheckCircle className="w-6 h-6 text-purple-600" />
          </div>

          <div className="bg-purple-50/70 border border-purple-200 rounded-2xl p-4 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-slate-900 text-sm">ליאל אבידור (Liel Avidor)</h3>
                <span className="text-[11px] px-2 py-0.5 rounded bg-purple-200 text-purple-800 font-bold">Owner 2</span>
              </div>
              <p className="text-xs font-mono text-purple-900 mt-1">liel.avidor@msmail.ariel.ac.il</p>
            </div>
            <CheckCircle className="w-6 h-6 text-purple-600" />
          </div>
        </div>
      </div>

      {/* Infrastructure & Services Status */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-2">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <h4 className="font-bold text-slate-900 text-sm">PostgreSQL 16</h4>
              <p className="text-xs text-slate-500">מסד נתונים יחיד ומאוחד</p>
            </div>
          </div>
          <div className="pt-2 text-xs text-slate-600 space-y-1">
            <div className="flex justify-between">
              <span>מזהים:</span>
              <span className="font-mono font-bold text-blue-700">UUID Primary Keys</span>
            </div>
            <div className="flex justify-between">
              <span>סבב נוכחות יחיד:</span>
              <span className="font-semibold text-emerald-600">Partial Unique Index</span>
            </div>
            <div className="flex justify-between">
              <span>חלוקה לתרגולים:</span>
              <span className="font-semibold text-indigo-600">Half-Open Intervals</span>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-2">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-indigo-50 text-indigo-600">
              <Server className="w-5 h-5" />
            </div>
            <div>
              <h4 className="font-bold text-slate-900 text-sm">FastAPI + Redis 7</h4>
              <p className="text-xs text-slate-500">תשתית שרת ומשימות רקע</p>
            </div>
          </div>
          <div className="pt-2 text-xs text-slate-600 space-y-1">
            <div className="flex justify-between">
              <span>סביבה:</span>
              <span className="font-mono text-slate-800">Docker Compose</span>
            </div>
            <div className="flex justify-between">
              <span>תור משימות:</span>
              <span className="font-semibold text-emerald-600">Redis Background Worker</span>
            </div>
            <div className="flex justify-between">
              <span>אחסון אובייקטים:</span>
              <span className="font-semibold text-amber-600">MinIO (S3-Compatible)</span>
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-2">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-purple-50 text-purple-600">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <h4 className="font-bold text-slate-900 text-sm">שכבת בינה מלאכותית (AI)</h4>
              <p className="text-xs text-slate-500">מודל מקומי ללא עלות</p>
            </div>
          </div>
          <div className="pt-2 text-xs text-slate-600 space-y-1">
            <div className="flex justify-between">
              <span>ספק פעיל:</span>
              <span className="font-bold text-purple-700">Deterministic Mock</span>
            </div>
            <div className="flex justify-between">
              <span>עלות שימוש:</span>
              <span className="font-bold text-emerald-600">0$ (ללא צורך במפתח)</span>
            </div>
            <div className="flex justify-between">
              <span>הרחבה עתידית:</span>
              <span className="text-slate-600">Gemini / Ollama / OpenAI</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
