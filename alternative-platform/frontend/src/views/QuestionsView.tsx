import React, { useCallback, useEffect, useState } from 'react';
import { MessageSquare, Loader2, AlertCircle, Send, Trash2 } from 'lucide-react';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { Comment, CommentCategory, Course, Lesson, NavigationSection, User } from '../types';
import { api, ApiError } from '../services/api';

const CATEGORY_LABELS: Record<CommentCategory, string> = {
  QUESTION: '❓ שאלה',
  THOUGHT: '💭 מחשבה',
  REFLECTION: '🔍 התבוננות',
  SUGGESTION: '💡 הצעה',
};

const CATEGORY_COLORS: Record<CommentCategory, string> = {
  QUESTION: 'bg-blue-100 text-blue-800',
  THOUGHT: 'bg-purple-100 text-purple-800',
  REFLECTION: 'bg-amber-100 text-amber-800',
  SUGGESTION: 'bg-emerald-100 text-emerald-800',
};

interface QuestionsViewProps {
  onNavigate: (section: NavigationSection) => void;
  currentUser: User | null;
  courses: Course[];
  lessons: Lesson[];
  embedded?: boolean;
  initialLessonId?: string;
  lockedLessonId?: string;
  onSelectLesson?: (lessonId: string) => void;
}

export const QuestionsView: React.FC<QuestionsViewProps> = ({
  onNavigate,
  currentUser,
  courses,
  lessons,
  embedded = false,
  initialLessonId = '',
  lockedLessonId = '',
  onSelectLesson,
}) => {
  const [selectedLessonId, setSelectedLessonId] = useState<string>(lockedLessonId || initialLessonId);

  useEffect(() => {
    if (lockedLessonId) {
      setSelectedLessonId(lockedLessonId);
    } else if (initialLessonId) {
      setSelectedLessonId(initialLessonId);
    }
  }, [lockedLessonId, initialLessonId]);

  const handleLessonChange = (id: string) => {
    setSelectedLessonId(id);
    onSelectLesson?.(id);
  };
  const [comments, setComments] = useState<Comment[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Create comment form
  const [newCategory, setNewCategory] = useState<CommentCategory>('QUESTION');
  const [newContent, setNewContent] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Reply form
  const [replyingTo, setReplyingTo] = useState<string | null>(null);
  const [replyContent, setReplyContent] = useState('');
  const [replyVisibility, setReplyVisibility] = useState<'PUBLIC' | 'PRIVATE'>('PUBLIC');
  const [replySubmitting, setReplySubmitting] = useState(false);

  const isStaff = currentUser
    ? ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'].includes(currentUser.active_role)
    : false;

  const loadComments = useCallback(async (lessonId: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getComments(lessonId);
      setComments(data);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בטעינת הערות');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedLessonId) loadComments(selectedLessonId);
    else setComments([]);
  }, [selectedLessonId, loadComments]);

  // Real-time WebSocket updates for new comments and replies
  useEffect(() => {
    if (!selectedLessonId) return;
    const token = api.getToken();
    if (!token) return;
    const apiUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';
    const wsBase = apiUrl.startsWith('/')
      ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}${apiUrl}`
      : apiUrl.replace(/^http/, 'ws');
    const wsUrl = `${wsBase}/ws/lessons/${selectedLessonId}?token=${encodeURIComponent(token)}`;
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(wsUrl);
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type?.startsWith('comment_')) {
            loadComments(selectedLessonId);
          }
        } catch {
          // ignore malformed messages
        }
      };
    } catch {
      // fallback silently if WS unavailable
    }
    return () => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [selectedLessonId, loadComments]);

  const handleCreateComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContent.trim() || !selectedLessonId) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createComment(selectedLessonId, { category: newCategory, content: newContent.trim() });
      setComments(prev => [...prev, created]);
      setNewContent('');
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בשמירת ההערה');
    } finally {
      setSubmitting(false);
    }
  };

  const handleReply = async (commentId: string) => {
    if (!replyContent.trim()) return;
    setReplySubmitting(true);
    try {
      await api.replyToComment(commentId, { content: replyContent.trim(), visibility: replyVisibility });
      setReplyingTo(null);
      setReplyContent('');
      await loadComments(selectedLessonId);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בשמירת התגובה');
    } finally {
      setReplySubmitting(false);
    }
  };

  const handleDelete = async (commentId: string) => {
    if (!confirm('האם למחוק הערה זו?')) return;
    try {
      await api.deleteComment(commentId);
      setComments(prev => prev.filter(c => c.id !== commentId));
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה במחיקת ההערה');
    }
  };

  return (
    <div className="animate-fade-in space-y-6">
      {!embedded && <Breadcrumbs items={[{ label: 'שאלות והערות' }]} onNavigate={onNavigate} />}

      {/* Header */}
      {!lockedLessonId && (
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center ring-4 ring-blue-100">
            <MessageSquare className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold font-display text-slate-900">שאלות והערות</h1>
            <p className="text-sm text-slate-500">פיד שאלות חי — בחר שיעור להצגת ההערות</p>
          </div>
        </div>
      )}

      {/* Lesson selector (hidden when locked to Lesson Workspace) */}
      {!lockedLessonId && (
      <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-4">
        <label className="block text-sm font-semibold text-slate-700 mb-2">בחר שיעור</label>
        <select
          className="w-full border border-slate-300 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          value={selectedLessonId}
          onChange={e => handleLessonChange(e.target.value)}
        >
          <option value="">— בחר שיעור —</option>
          {lessons.map(l => {
            const course = courses.find(c => c.id === l.course_id);
            return (
              <option key={l.id} value={l.id}>
                {course?.name} — {l.title} ({l.lesson_type === 'TUTORIAL' ? 'תרגול' : 'הרצאה'})
              </option>
            );
          })}
        </select>
      </div>
      )}

      {!selectedLessonId && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-12 text-center text-slate-400">
          <MessageSquare className="w-10 h-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">בחר שיעור כדי לראות הערות</p>
        </div>
      )}

      {selectedLessonId && loading && (
        <div className="flex items-center justify-center py-12 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin ml-2" />
          <span className="text-sm">טוען הערות...</span>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-3 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">
          <AlertCircle className="w-5 h-5 flex-shrink-0" />
          {error}
        </div>
      )}

      {/* Create comment form (always visible when lesson selected) */}
      {selectedLessonId && !loading && (
        <form onSubmit={handleCreateComment} className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
          <h3 className="font-semibold text-slate-800 text-sm">הוסף הערה חדשה</h3>
          <div className="flex gap-2 flex-wrap">
            {(['QUESTION', 'THOUGHT', 'REFLECTION', 'SUGGESTION'] as CommentCategory[]).map(cat => (
              <button
                key={cat}
                type="button"
                onClick={() => setNewCategory(cat)}
                className={`px-3.5 py-2 min-h-[38px] rounded-full text-xs font-medium transition-all ${
                  newCategory === cat
                    ? CATEGORY_COLORS[cat] + ' ring-2 ring-offset-1 ring-current'
                    : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
                }`}
              >
                {CATEGORY_LABELS[cat]}
              </button>
            ))}
          </div>
          <textarea
            className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
            rows={3}
            placeholder="כתוב הערה, שאלה, מחשבה או הצעה..."
            value={newContent}
            onChange={e => setNewContent(e.target.value)}
            required
          />
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting || !newContent.trim()}
              className="flex items-center gap-2 px-5 py-2.5 min-h-[44px] bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-medium rounded-xl transition-colors"
            >
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              שלח
            </button>
          </div>
        </form>
      )}

      {/* Comments list */}
      {selectedLessonId && !loading && comments.length === 0 && !error && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-10 text-center text-slate-400">
          <MessageSquare className="w-8 h-8 mx-auto mb-2 opacity-30" />
          <p className="text-sm">אין הערות לשיעור זה עדיין</p>
        </div>
      )}

      {comments.map(comment => (
        <div key={comment.id} className="bg-white rounded-2xl border border-slate-200 shadow-card p-5 space-y-3">
          {/* Comment header */}
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <div className="w-8 h-8 rounded-full bg-slate-200 flex items-center justify-center text-slate-600 text-xs font-bold">
                {comment.author_name.charAt(0)}
              </div>
              <div>
                <span className="text-sm font-semibold text-slate-900">{comment.author_name}</span>
                <span className="text-xs text-slate-400 mr-2">
                  {new Date(comment.created_at).toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' })}
                </span>
              </div>
              <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${CATEGORY_COLORS[comment.category]}`}>
                {CATEGORY_LABELS[comment.category]}
              </span>
            </div>
            {(isStaff || comment.author_id === currentUser?.id) && (
              <button
                onClick={() => handleDelete(comment.id)}
                className="text-slate-300 hover:text-red-500 transition-colors"
                title="מחק הערה"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}
          </div>

          <p className="text-sm text-slate-700 leading-relaxed">{comment.content}</p>

          {/* Replies */}
          {comment.replies.length > 0 && (
            <div className="border-r-2 border-blue-200 pr-4 space-y-2">
              {comment.replies.map(reply => (
                <div key={reply.id} className="text-sm space-y-0.5">
                  <div className="flex items-center gap-1 text-xs">
                    <span className="font-semibold text-slate-700">{reply.author_name}</span>
                    <span className="text-slate-400">·</span>
                    <span className="text-slate-400">
                      {new Date(reply.created_at).toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' })}
                    </span>
                    {reply.visibility === 'PRIVATE' && (
                      <span className="px-1.5 py-0.5 bg-amber-100 text-amber-700 rounded text-[10px] font-medium">פרטי</span>
                    )}
                  </div>
                  <p className="text-slate-600">{reply.content}</p>
                </div>
              ))}
            </div>
          )}

          {/* Reply form (staff only) */}
          {isStaff && (
            <div>
              {replyingTo === comment.id ? (
                <div className="space-y-2">
                  <textarea
                    className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-blue-500"
                    rows={2}
                    placeholder="כתוב תגובה..."
                    value={replyContent}
                    onChange={e => setReplyContent(e.target.value)}
                    autoFocus
                  />
                  <div className="flex items-center gap-3">
                    <select
                      className="border border-slate-200 rounded-lg px-2 py-1 text-xs"
                      value={replyVisibility}
                      onChange={e => setReplyVisibility(e.target.value as 'PUBLIC' | 'PRIVATE')}
                    >
                      <option value="PUBLIC">פומבי</option>
                      <option value="PRIVATE">פרטי (רק לסטודנט)</option>
                    </select>
                    <button
                      onClick={() => handleReply(comment.id)}
                      disabled={replySubmitting || !replyContent.trim()}
                      className="px-3 py-1 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-medium rounded-lg transition-colors flex items-center gap-1"
                    >
                      {replySubmitting ? <Loader2 className="w-3 h-3 animate-spin" /> : <Send className="w-3 h-3" />}
                      שלח תגובה
                    </button>
                    <button
                      onClick={() => { setReplyingTo(null); setReplyContent(''); }}
                      className="text-xs text-slate-400 hover:text-slate-600"
                    >
                      ביטול
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  onClick={() => { setReplyingTo(comment.id); setReplyContent(''); }}
                  className="text-xs text-blue-600 hover:text-blue-700 font-medium transition-colors"
                >
                  + הגב
                </button>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
};
