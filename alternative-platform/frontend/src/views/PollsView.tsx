import React, { useCallback, useEffect, useState } from 'react';
import { BarChart3, Plus, Loader2, AlertCircle, CheckCircle, X } from 'lucide-react';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { Course, Lesson, NavigationSection, Poll, PollType, PollVisibility, User } from '../types';
import { api, ApiError } from '../services/api';

const POLL_TYPE_LABELS: Record<PollType, string> = {
  MULTIPLE_CHOICE: 'בחירה יחידה',
  CHECKBOXES: 'ריבוי בחירות',
  TRUE_FALSE: 'נכון / לא נכון',
  SHORT_ANSWER: 'תשובה פתוחה',
  RATING_SCALE: 'סולם דירוג',
};

interface PollsViewProps {
  onNavigate: (section: NavigationSection) => void;
  currentUser: User | null;
  courses: Course[];
  lessons: Lesson[];
  embedded?: boolean;
  initialLessonId?: string;
  lockedLessonId?: string;
  onSelectLesson?: (lessonId: string) => void;
}

export const PollsView: React.FC<PollsViewProps> = ({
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
  const [polls, setPolls] = useState<Poll[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isStaff = currentUser
    ? ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'].includes(currentUser.active_role)
    : false;

  // Create poll form state
  const [showCreate, setShowCreate] = useState(false);
  const [newQuestion, setNewQuestion] = useState('');
  const [newPollType, setNewPollType] = useState<PollType>('MULTIPLE_CHOICE');
  const [newVisibility, setNewVisibility] = useState<PollVisibility>('LECTURER_ONLY');
  const [newOptions, setNewOptions] = useState<string[]>(['', '']);
  const [ratingMin, setRatingMin] = useState(1);
  const [ratingMax, setRatingMax] = useState(5);
  const [creating, setCreating] = useState(false);

  // Response state per poll
  const [selectedOptions, setSelectedOptions] = useState<Record<string, string[]>>({});
  const [textAnswers, setTextAnswers] = useState<Record<string, string>>({});
  const [ratingValues, setRatingValues] = useState<Record<string, number>>({});
  const [submittingPoll, setSubmittingPoll] = useState<string | null>(null);
  const [submittedPolls, setSubmittedPolls] = useState<Set<string>>(new Set());
  const [closingPoll, setClosingPoll] = useState<string | null>(null);

  const loadPolls = useCallback(async (lessonId: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getPolls(lessonId);
      setPolls(data);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בטעינת סקרים');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedLessonId) loadPolls(selectedLessonId);
    else setPolls([]);
  }, [selectedLessonId, loadPolls]);

  // Real-time WebSocket updates for live poll counts & auto-close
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
          if (msg.type?.startsWith('poll_')) {
            loadPolls(selectedLessonId);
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
  }, [selectedLessonId, loadPolls]);

  const handleCreatePoll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedLessonId || !newQuestion.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const opts = newPollType === 'TRUE_FALSE' ? [] : newOptions.filter(o => o.trim());
      await api.createPoll(selectedLessonId, {
        lesson_id: selectedLessonId,
        question: newQuestion.trim(),
        poll_type: newPollType,
        visibility: newVisibility,
        options: opts,
        rating_min: ratingMin,
        rating_max: ratingMax,
      });
      setNewQuestion('');
      setNewOptions(['', '']);
      setShowCreate(false);
      await loadPolls(selectedLessonId);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה ביצירת סקר');
    } finally {
      setCreating(false);
    }
  };

  const handleClosePoll = async (pollId: string) => {
    setClosingPoll(pollId);
    try {
      await api.closePoll(pollId);
      await loadPolls(selectedLessonId);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בסגירת הסקר');
    } finally {
      setClosingPoll(null);
    }
  };

  const handleSubmitResponse = async (poll: Poll) => {
    setSubmittingPoll(poll.id);
    setError(null);
    try {
      let answers: Array<{ option_id?: string; text_answer?: string; rating_value?: number }> = [];

      if (poll.poll_type === 'SHORT_ANSWER') {
        answers = [{ text_answer: textAnswers[poll.id] || '' }];
      } else if (poll.poll_type === 'RATING_SCALE') {
        answers = [{ rating_value: ratingValues[poll.id] }];
      } else {
        const opts = selectedOptions[poll.id] || [];
        answers = opts.map(optId => ({ option_id: optId }));
      }

      await api.submitPollResponse(poll.id, answers);
      setSubmittedPolls(prev => new Set([...prev, poll.id]));
      await loadPolls(selectedLessonId);
    } catch (e: any) {
      setError(e instanceof ApiError ? e.message : 'שגיאה בהגשת תשובה');
    } finally {
      setSubmittingPoll(null);
    }
  };

  const toggleOption = (pollId: string, optionId: string, multi: boolean) => {
    setSelectedOptions(prev => {
      const current = prev[pollId] || [];
      if (multi) {
        return {
          ...prev,
          [pollId]: current.includes(optionId)
            ? current.filter(id => id !== optionId)
            : [...current, optionId],
        };
      } else {
        return { ...prev, [pollId]: [optionId] };
      }
    });
  };

  return (
    <div className="animate-fade-in space-y-6">
      {!embedded && <Breadcrumbs items={[{ label: 'סקרי זמן-אמת' }]} onNavigate={onNavigate} />}

      {/* Header */}
      {!lockedLessonId ? (
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center ring-4 ring-indigo-100">
              <BarChart3 className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold font-display text-slate-900">סקרי זמן-אמת</h1>
              <p className="text-sm text-slate-500">סקרים אינטראקטיביים לשיעור עם תוצאות מידיות</p>
            </div>
          </div>
          {isStaff && selectedLessonId && (
            <button
              onClick={() => setShowCreate(!showCreate)}
              className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-xl transition-colors"
            >
              <Plus className="w-4 h-4" />
              סקר חדש
            </button>
          )}
        </div>
      ) : (
        <div className="flex items-center justify-between gap-4 bg-white rounded-xl border border-slate-200/90 px-4 py-2.5">
          <div className="flex items-center gap-2 text-xs text-slate-700 font-semibold">
            <BarChart3 className="w-4 h-4 text-indigo-600" />
            <span>סקרי זמן-אמת לשיעור</span>
          </div>
          {isStaff && selectedLessonId && (
            <button
              onClick={() => setShowCreate(!showCreate)}
              className="flex items-center gap-1.5 px-3.5 py-2 min-h-[40px] bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-lg transition-colors whitespace-nowrap"
            >
              <Plus className="w-3.5 h-3.5" />
              סקר חדש
            </button>
          )}
        </div>
      )}

      {/* Lesson selector (hidden when locked to Lesson Workspace) */}
      {!lockedLessonId && (
      <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-4">
        <label className="block text-sm font-semibold text-slate-700 mb-2">בחר שיעור</label>
        <select
          className="w-full border border-slate-300 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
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

      {error && (
        <div className="flex items-center gap-3 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm">
          <AlertCircle className="w-5 h-5 flex-shrink-0" />
          {error}
        </div>
      )}

      {/* Create poll form */}
      {isStaff && showCreate && selectedLessonId && (
        <form onSubmit={handleCreatePoll} className="bg-white rounded-2xl border border-indigo-200 shadow-card p-5 space-y-4">
          <h3 className="font-semibold text-slate-800">יצירת סקר חדש</h3>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">שאלה</label>
            <input
              className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              placeholder="מה השאלה?"
              value={newQuestion}
              onChange={e => setNewQuestion(e.target.value)}
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">סוג סקר</label>
              <select
                className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                value={newPollType}
                onChange={e => setNewPollType(e.target.value as PollType)}
              >
                {(Object.keys(POLL_TYPE_LABELS) as PollType[]).map(t => (
                  <option key={t} value={t}>{POLL_TYPE_LABELS[t]}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">נראות</label>
              <select
                className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                value={newVisibility}
                onChange={e => setNewVisibility(e.target.value as PollVisibility)}
              >
                <option value="LECTURER_ONLY">סגל בלבד</option>
                <option value="EVERYONE">כולם</option>
              </select>
            </div>
          </div>

          {/* Options input for choice-based polls */}
          {(newPollType === 'MULTIPLE_CHOICE' || newPollType === 'CHECKBOXES') && (
            <div className="space-y-2">
              <label className="block text-xs font-medium text-slate-600">אפשרויות (לפחות 2)</label>
              {newOptions.map((opt, i) => (
                <div key={i} className="flex gap-2">
                  <input
                    className="flex-1 border border-slate-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    placeholder={`אפשרות ${i + 1}`}
                    value={opt}
                    onChange={e => {
                      const opts = [...newOptions];
                      opts[i] = e.target.value;
                      setNewOptions(opts);
                    }}
                  />
                  {newOptions.length > 2 && (
                    <button type="button" onClick={() => setNewOptions(newOptions.filter((_, idx) => idx !== i))} className="text-slate-400 hover:text-red-500">
                      <X className="w-4 h-4" />
                    </button>
                  )}
                </div>
              ))}
              <button type="button" onClick={() => setNewOptions([...newOptions, ''])} className="text-xs text-indigo-600 hover:text-indigo-700 font-medium">
                + הוסף אפשרות
              </button>
            </div>
          )}

          {/* Rating range */}
          {newPollType === 'RATING_SCALE' && (
            <div className="flex gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">מינימום</label>
                <input type="number" min={1} max={9} value={ratingMin} onChange={e => setRatingMin(Number(e.target.value))}
                  className="w-20 border border-slate-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">מקסימום</label>
                <input type="number" min={2} max={10} value={ratingMax} onChange={e => setRatingMax(Number(e.target.value))}
                  className="w-20 border border-slate-200 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
              </div>
            </div>
          )}

          <div className="flex gap-2 justify-end">
            <button type="button" onClick={() => setShowCreate(false)} className="px-4 py-2 text-sm text-slate-500 hover:text-slate-700">
              ביטול
            </button>
            <button type="submit" disabled={creating} className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium rounded-xl flex items-center gap-2 transition-colors">
              {creating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
              צור סקר
            </button>
          </div>
        </form>
      )}

      {!selectedLessonId && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-12 text-center text-slate-400">
          <BarChart3 className="w-10 h-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">בחר שיעור כדי לראות סקרים</p>
        </div>
      )}

      {selectedLessonId && loading && (
        <div className="flex items-center justify-center py-12 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin ml-2" />
          <span className="text-sm">טוען סקרים...</span>
        </div>
      )}

      {selectedLessonId && !loading && polls.length === 0 && !error && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-10 text-center text-slate-400">
          <BarChart3 className="w-8 h-8 mx-auto mb-2 opacity-30" />
          <p className="text-sm">אין סקרים לשיעור זה עדיין</p>
        </div>
      )}

      {/* Poll cards */}
      {polls.map(poll => {
        const isOpen = poll.status === 'OPEN';
        const hasSubmitted = submittedPolls.has(poll.id);
        const canRespond = !isStaff && isOpen && !hasSubmitted;
        const showResults = !!poll.results || !!poll.text_responses || poll.rating_average != null;

        return (
          <div key={poll.id} className={`bg-white rounded-2xl border shadow-card p-5 space-y-4 ${isOpen ? 'border-indigo-200' : 'border-slate-200'}`}>
            {/* Poll header */}
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className={`w-2 h-2 rounded-full ${isOpen ? 'bg-green-500' : 'bg-slate-300'}`} />
                  <span className="text-xs font-medium text-slate-500">{isOpen ? 'פתוח' : 'סגור'}</span>
                  {poll.auto_closed && <span className="text-xs text-indigo-500 font-medium">נסגר אוטומטית</span>}
                  <span className="text-xs text-slate-400">{POLL_TYPE_LABELS[poll.poll_type]}</span>
                  <span className="text-xs text-slate-400">|</span>
                  <span className="text-xs text-slate-400">
                    {poll.visibility === 'EVERYONE' ? '👁 כולם' : '🔒 סגל בלבד'}
                  </span>
                </div>
                <h3 className="font-semibold text-slate-900 text-sm">{poll.question}</h3>
              </div>
              {isStaff && isOpen && (
                <button
                  onClick={() => handleClosePoll(poll.id)}
                  disabled={closingPoll === poll.id}
                  className="px-3 py-1 text-xs bg-red-50 hover:bg-red-100 text-red-700 rounded-lg transition-colors font-medium flex items-center gap-1 flex-shrink-0"
                >
                  {closingPoll === poll.id ? <Loader2 className="w-3 h-3 animate-spin" /> : null}
                  סגור סקר
                </button>
              )}
            </div>

            {/* Staff stats */}
            {isStaff && (
              <div className="flex gap-4 text-xs text-slate-500">
                <span>משתתפים: <strong>{poll.participant_count}</strong> ({poll.participant_count === 0 ? 'אין snapshot' : 'snapshot נוכחות'})</span>
                <span>הגישו תשובה: <strong>{poll.response_count}</strong></span>
              </div>
            )}

            {/* Response input (students, open poll, not yet submitted) */}
            {canRespond && (
              <div className="space-y-3">
                {(poll.poll_type === 'MULTIPLE_CHOICE' || poll.poll_type === 'TRUE_FALSE') && (
                  <div className="space-y-2">
                    {poll.options.map(opt => (
                      <label key={opt.id} className="flex items-center gap-3 p-3 rounded-xl border border-slate-200 hover:border-indigo-300 cursor-pointer transition-colors">
                        <input
                          type="radio"
                          name={`poll_${poll.id}`}
                          checked={(selectedOptions[poll.id] || []).includes(opt.id)}
                          onChange={() => toggleOption(poll.id, opt.id, false)}
                          className="accent-indigo-600"
                        />
                        <span className="text-sm text-slate-700">{opt.option_text}</span>
                      </label>
                    ))}
                  </div>
                )}

                {poll.poll_type === 'CHECKBOXES' && (
                  <div className="space-y-2">
                    {poll.options.map(opt => (
                      <label key={opt.id} className="flex items-center gap-3 p-3 rounded-xl border border-slate-200 hover:border-indigo-300 cursor-pointer transition-colors">
                        <input
                          type="checkbox"
                          checked={(selectedOptions[poll.id] || []).includes(opt.id)}
                          onChange={() => toggleOption(poll.id, opt.id, true)}
                          className="accent-indigo-600"
                        />
                        <span className="text-sm text-slate-700">{opt.option_text}</span>
                      </label>
                    ))}
                  </div>
                )}

                {poll.poll_type === 'SHORT_ANSWER' && (
                  <textarea
                    className="w-full border border-slate-200 rounded-xl px-3 py-2 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    rows={3}
                    placeholder="כתוב תשובתך כאן..."
                    value={textAnswers[poll.id] || ''}
                    onChange={e => setTextAnswers(prev => ({ ...prev, [poll.id]: e.target.value }))}
                  />
                )}

                {poll.poll_type === 'RATING_SCALE' && (
                  <div className="space-y-2">
                    <div className="flex gap-2 flex-wrap">
                      {Array.from({ length: poll.rating_max - poll.rating_min + 1 }, (_, i) => i + poll.rating_min).map(val => (
                        <button
                          key={val}
                          type="button"
                          onClick={() => setRatingValues(prev => ({ ...prev, [poll.id]: val }))}
                          className={`w-10 h-10 rounded-xl text-sm font-semibold transition-all ${
                            ratingValues[poll.id] === val
                              ? 'bg-indigo-600 text-white shadow-md'
                              : 'bg-slate-100 text-slate-600 hover:bg-indigo-100'
                          }`}
                        >
                          {val}
                        </button>
                      ))}
                    </div>
                    <div className="flex justify-between text-xs text-slate-400">
                      <span>{poll.rating_min}</span>
                      <span>{poll.rating_max}</span>
                    </div>
                  </div>
                )}

                <button
                  onClick={() => handleSubmitResponse(poll)}
                  disabled={submittingPoll === poll.id}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium rounded-xl transition-colors flex items-center gap-2"
                >
                  {submittingPoll === poll.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
                  הגש תשובה
                </button>
              </div>
            )}

            {hasSubmitted && (
              <div className="flex items-center gap-2 text-sm text-green-700 bg-green-50 rounded-xl px-3 py-2">
                <CheckCircle className="w-4 h-4" />
                תשובתך הוגשה בהצלחה
              </div>
            )}

            {/* Results */}
            {showResults && (
              <div className="border-t border-slate-100 pt-4 space-y-3">
                <h4 className="text-xs font-semibold text-slate-600 uppercase tracking-wide">תוצאות</h4>

                {poll.results && poll.results.map(r => (
                  <div key={r.option_id || r.option_text} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-700">{r.option_text}</span>
                      <span className="text-slate-500">{r.count} ({r.percentage}%)</span>
                    </div>
                    <div className="w-full bg-slate-100 rounded-full h-2">
                      <div
                        className="bg-indigo-500 h-2 rounded-full transition-all"
                        style={{ width: `${r.percentage}%` }}
                      />
                    </div>
                  </div>
                ))}

                {poll.text_responses && (
                  <div className="space-y-1">
                    {poll.text_responses.map((txt, i) => (
                      <div key={i} className="text-xs text-slate-600 bg-slate-50 rounded-lg p-2">{txt}</div>
                    ))}
                  </div>
                )}

                {poll.rating_average != null && (
                  <div className="text-sm text-slate-700">
                    ממוצע דירוג: <strong className="text-indigo-700">{poll.rating_average}</strong> / {poll.rating_max}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
