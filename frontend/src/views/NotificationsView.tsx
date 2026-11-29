import React, { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCheck, Loader2, AlertCircle } from 'lucide-react';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { Lesson, LessonWorkspaceTab, NavigationSection, Notification, User } from '../types';
import { api, ApiError } from '../services/api';

const TYPE_ICONS: Record<string, string> = {
  ATTENDANCE: '📋',
  MANUAL_REQUEST: '🙋',
  MANUAL_REQUEST_REVIEW: '✅',
  GPS_FALLBACK: '📍',
  POLL: '📊',
  COMMENT: '💬',
  REPLY: '↩️',
  GENERAL: '🔔',
  TEST: '🧪',
};

interface NotificationsViewProps {
  onNavigate: (section: NavigationSection) => void;
  currentUser: User | null;
  lessons?: Lesson[];
  onOpenLesson?: (courseId: string, lessonId: string, tab?: LessonWorkspaceTab) => void;
}

export const NotificationsView: React.FC<NotificationsViewProps> = ({
  onNavigate,
  currentUser,
  lessons = [],
  onOpenLesson,
}) => {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [markingAll, setMarkingAll] = useState(false);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getNotifications();
      setNotifications(data);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בטעינת התראות');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (currentUser) loadNotifications();
  }, [currentUser, loadNotifications]);

  const handleMarkRead = async (id: string) => {
    try {
      await api.markNotificationsRead([id]);
      setNotifications(prev =>
        prev.map(n => n.id === id ? { ...n, is_read: true } : n)
      );
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בסימון קריאה');
    }
  };

  const handleMarkAllRead = async () => {
    setMarkingAll(true);
    try {
      await api.markAllNotificationsRead();
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בסימון כל ההתראות');
    } finally {
      setMarkingAll(false);
    }
  };

  const unreadCount = notifications.filter(n => !n.is_read).length;

  return (
    <div className="animate-fade-in space-y-6">
      <Breadcrumbs items={[{ label: 'התראות' }]} onNavigate={onNavigate} />

      {/* Header */}
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center ring-4 ring-blue-100 relative">
            <Bell className="w-6 h-6" />
            {unreadCount > 0 && (
              <span className="absolute -top-1 -left-1 w-5 h-5 bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center">
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </div>
          <div>
            <h1 className="text-2xl font-bold font-display text-slate-900">התראות מערכת</h1>
            <p className="text-sm text-slate-500">
              {unreadCount > 0 ? `${unreadCount} התראות שלא נקראו` : 'כל ההתראות נקראו'}
            </p>
          </div>
        </div>
        {unreadCount > 0 && (
          <button
            onClick={handleMarkAllRead}
            disabled={markingAll}
            className="flex items-center gap-2 px-4 py-2 bg-blue-50 hover:bg-blue-100 text-blue-700 text-sm font-medium rounded-xl transition-colors disabled:opacity-50"
          >
            {markingAll ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCheck className="w-4 h-4" />}
            סמן הכל כנקרא
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-center gap-3 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">
          <AlertCircle className="w-5 h-5 flex-shrink-0" />
          {error}
        </div>
      )}

      {loading && (
        <div className="flex items-center justify-center py-12 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin ml-2" />
          <span className="text-sm">טוען התראות...</span>
        </div>
      )}

      {!loading && notifications.length === 0 && !error && (
        <div className="bg-white rounded-3xl border border-slate-200 shadow-card p-12 text-center space-y-5">
          <div className="w-16 h-16 rounded-2xl bg-slate-100 text-slate-300 flex items-center justify-center mx-auto">
            <Bell className="w-8 h-8" />
          </div>
          <div className="space-y-2">
            <h2 className="text-xl font-bold font-display text-slate-700">אין התראות כרגע</h2>
            <p className="text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
              כשיהיו עדכונים על שיעורים, נוכחות, שאלות חדשות, או סקרים פעילים — הם יופיעו כאן.
            </p>
          </div>
        </div>
      )}

      {/* Notification list */}
      {notifications.length > 0 && (
        <div className="space-y-2">
          {notifications.map(notif => {
            const targetLesson = notif.reference_id
              ? lessons.find(l => l.id === notif.reference_id)
              : undefined;
            const isAttendanceNotif =
              ['MANUAL_REQUEST', 'MANUAL_REQUEST_REVIEW', 'GPS_FALLBACK', 'ATTENDANCE'].includes(
                notif.notification_type
              ) && !!targetLesson && !!onOpenLesson;

            return (
              <div
                key={notif.id}
                onClick={async () => {
                  if (isAttendanceNotif && targetLesson && onOpenLesson) {
                    if (!notif.is_read) await handleMarkRead(notif.id);
                    onOpenLesson(targetLesson.course_id, targetLesson.id, 'attendance');
                  }
                }}
                className={`bg-white rounded-2xl border shadow-card p-4 flex items-start gap-4 transition-all ${
                  !notif.is_read ? 'border-blue-200 bg-blue-50/30' : 'border-slate-200'
                } ${isAttendanceNotif ? 'cursor-pointer hover:border-blue-400' : ''}`}
              >
                <div className="text-2xl flex-shrink-0 mt-0.5">
                  {TYPE_ICONS[notif.notification_type] || TYPE_ICONS.GENERAL}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-start justify-between gap-2">
                    <h4 className={`text-sm font-semibold ${!notif.is_read ? 'text-slate-900' : 'text-slate-600'}`}>
                      {notif.title}
                    </h4>
                    <span className="text-[11px] text-slate-400 flex-shrink-0">
                      {new Date(notif.created_at).toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' })}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">{notif.message}</p>
                  {isAttendanceNotif && (
                    <span className="inline-block text-[11px] font-semibold text-blue-600 mt-1">
                      לחץ לפתיחת מסך הנוכחות בשיעור ←
                    </span>
                  )}
                </div>
                {!notif.is_read && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleMarkRead(notif.id);
                    }}
                    className="flex-shrink-0 text-xs text-blue-600 hover:text-blue-700 font-medium transition-colors whitespace-nowrap"
                  >
                    סמן כנקרא
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
