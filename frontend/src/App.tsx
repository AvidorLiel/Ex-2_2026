import React, { useCallback, useEffect, useState } from 'react';
import { User, UserRole, Course, CourseWorkspaceTab, Lesson, LessonWorkspaceTab, NavigationSection } from './types';
import { Sidebar } from './components/Sidebar';
import { AppHeader } from './components/AppHeader';
import { LoginPage } from './components/LoginPage';
import { DashboardView } from './views/DashboardView';
import { CoursesView } from './views/CoursesView';
import { CourseWorkspaceView } from './views/CourseWorkspaceView';
import { LessonWorkspaceView } from './views/LessonWorkspaceView';
import { AttendanceView } from './views/AttendanceView';
import { QuestionsView } from './views/QuestionsView';
import { PollsView } from './views/PollsView';
import { AiInsightsView } from './views/AiInsightsView';
import { HomeworkView } from './views/HomeworkView';
import { NotificationsView } from './views/NotificationsView';
import { SettingsView } from './views/SettingsView';
import { api } from './services/api';
import { AlertCircle, RefreshCw, Loader2 } from 'lucide-react';

const parseUrlState = () => {
  if (typeof window === 'undefined') {
    return { section: 'dashboard' as NavigationSection, courseId: '', tab: 'overview' as CourseWorkspaceTab, lessonId: '' };
  }
  const params = new URLSearchParams(window.location.search);
  const section = (params.get('section') as NavigationSection) || 'dashboard';
  const courseId = params.get('courseId') || '';
  const tab = (params.get('tab') as CourseWorkspaceTab) || 'overview';
  const lessonId = params.get('lessonId') || '';
  return { section, courseId, tab, lessonId };
};

export const App: React.FC = () => {
  const initialUrl = parseUrlState();
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [activeSection, setActiveSection] = useState<NavigationSection>(initialUrl.section);
  const [selectedCourseId, setSelectedCourseId] = useState<string>(initialUrl.courseId);
  const [workspaceTab, setWorkspaceTab] = useState<CourseWorkspaceTab>(initialUrl.tab);
  const [lessonTab, setLessonTab] = useState<LessonWorkspaceTab>(
    initialUrl.section === 'lesson_workspace' ? (initialUrl.tab as unknown as LessonWorkspaceTab) : 'overview'
  );
  const [selectedLessonId, setSelectedLessonId] = useState<string>(initialUrl.lessonId);
  const [courses, setCourses]   = useState<Course[]>([]);
  const [lessons, setLessons]   = useState<Lesson[]>([]);

  // Loading & Error States
  const [isLoadingAuth, setIsLoadingAuth] = useState<boolean>(false);
  const [isLoadingData, setIsLoadingData] = useState<boolean>(false);
  const [errorMessage, setErrorMessage]   = useState<string | null>(null);

  // Mobile sidebar state
  const [mobileNavOpen, setMobileNavOpen] = useState<boolean>(false);
  const [unreadNotifications, setUnreadNotifications] = useState<number>(0);

  // ── Restore session on mount ───────────────────────────
  useEffect(() => {
    const savedToken   = api.getToken();
    const savedUserJson = localStorage.getItem('ariel_current_user');
    if (savedToken && savedUserJson) {
      try {
        const parsed = JSON.parse(savedUserJson) as User;
        setCurrentUser(parsed);
      } catch {
        api.setToken(null);
      }
    }
  }, []);

  // ── Load academic data whenever user/role changes ──────
  useEffect(() => {
    if (currentUser) {
      loadAcademicData();
    } else {
      setCourses([]);
      setLessons([]);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser?.id, currentUser?.active_role]);

  // ── Sync navigation context to URL & handle back/forward ──
  const syncUrl = useCallback((
    section: NavigationSection,
    courseId: string,
    tab: string,
    lessonId: string,
    replace = false
  ) => {
    if (typeof window === 'undefined') return;
    const params = new URLSearchParams();
    params.set('section', section);
    if (section === 'course_workspace' && courseId) {
      params.set('courseId', courseId);
      params.set('tab', tab);
      if (lessonId) params.set('lessonId', lessonId);
    } else if (section === 'lesson_workspace' && lessonId) {
      if (courseId) params.set('courseId', courseId);
      params.set('lessonId', lessonId);
      params.set('tab', tab);
    }
    const newUrl = `${window.location.pathname}?${params.toString()}`;
    if (newUrl !== `${window.location.pathname}${window.location.search}`) {
      if (replace) {
        window.history.replaceState(null, '', newUrl);
      } else {
        window.history.pushState(null, '', newUrl);
      }
    }
  }, []);

  useEffect(() => {
    const onPopState = () => {
      const state = parseUrlState();
      setActiveSection(state.section);
      setSelectedCourseId(state.courseId);
      setWorkspaceTab(state.tab);
      if (state.section === 'lesson_workspace') {
        setLessonTab((state.tab as unknown as LessonWorkspaceTab) || 'overview');
      }
      setSelectedLessonId(state.lessonId);
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigateTo = useCallback((section: NavigationSection) => {
    setActiveSection(section);
    syncUrl(
      section,
      selectedCourseId,
      section === 'lesson_workspace' ? lessonTab : workspaceTab,
      selectedLessonId
    );
  }, [selectedCourseId, workspaceTab, lessonTab, selectedLessonId, syncUrl]);

  const openCourseWorkspace = useCallback((
    courseId: string,
    tab: CourseWorkspaceTab = 'overview',
    lessonId: string = ''
  ) => {
    setSelectedCourseId(courseId);
    setWorkspaceTab(tab);
    setSelectedLessonId(lessonId);
    setActiveSection('course_workspace');
    syncUrl('course_workspace', courseId, tab, lessonId);
  }, [syncUrl]);

  const openLessonWorkspace = useCallback((
    courseId: string,
    lessonId: string,
    tab: LessonWorkspaceTab = 'overview'
  ) => {
    setSelectedCourseId(courseId);
    setSelectedLessonId(lessonId);
    setLessonTab(tab);
    setActiveSection('lesson_workspace');
    syncUrl('lesson_workspace', courseId, tab, lessonId);
  }, [syncUrl]);

  // ── Close mobile nav on section change ────────────────
  useEffect(() => {
    setMobileNavOpen(false);
  }, [activeSection]);

  const loadAcademicData = async () => {
    setIsLoadingData(true);
    setErrorMessage(null);
    try {
      const fetchedCourses = await api.getCourses();
      setCourses(fetchedCourses);

      // Fetch lessons for all courses in parallel
      const lessonArrays = await Promise.all(
        fetchedCourses.map(course => api.getLessons(course.id))
      );
      setLessons(lessonArrays.flat());

      // Fetch unread notification count (non-blocking)
      api.getUnreadCount()
        .then(res => setUnreadNotifications(res.unread_count))
        .catch(() => setUnreadNotifications(0));
    } catch (err: any) {
      console.error('Failed to load academic data:', err);
      if (err.status === 401) {
        setCurrentUser(null);
      }
      setErrorMessage(err.message || 'שגיאה בטעינת נתונים אקדמיים מהשרת');
    } finally {
      setIsLoadingData(false);
    }
  };

  const handleDemoLogin = async (roleType: string) => {
    setIsLoadingAuth(true);
    setErrorMessage(null);
    try {
      const response = await api.demoLogin(roleType);
      setCurrentUser(response.user);
      setActiveSection('dashboard');
    } catch (err: any) {
      setErrorMessage(err.message || 'שגיאה בהתחברות לחשבון הדגמה');
    } finally {
      setIsLoadingAuth(false);
    }
  };

  const handleDemoStudentLogin = async (displayName: string) => {
    setIsLoadingAuth(true);
    setErrorMessage(null);
    try {
      const response = await api.demoStudentLogin(displayName);
      setCurrentUser(response.user);
      setActiveSection('dashboard');
    } catch (err: any) {
      setErrorMessage(err.message || 'שגיאה ביצירת חשבון סטודנט דמו');
    } finally {
      setIsLoadingAuth(false);
    }
  };

  const handleSwitchRole = async (targetRole: UserRole) => {
    if (!currentUser?.is_project_owner) return;
    setIsLoadingData(true);
    setErrorMessage(null);
    try {
      const response = await api.switchRole(targetRole);
      setCurrentUser(response.user);
    } catch (err: any) {
      setErrorMessage(err.message || 'שגיאה במעבר תפקיד');
    } finally {
      setIsLoadingData(false);
    }
  };

  const handleLogout = () => {
    api.setToken(null);
    setCurrentUser(null);
    setCourses([]);
    setLessons([]);
    setActiveSection('dashboard');
    setErrorMessage(null);
  };

  // ── Not logged in: show login page ────────────────────
  if (!currentUser) {
    return (
      <LoginPage
        isLoading={isLoadingAuth}
        errorMessage={errorMessage}
        onDemoLogin={handleDemoLogin}
        onDemoStudentLogin={handleDemoStudentLogin}
      />
    );
  }

  // ── Logged in: render app shell ───────────────────────
  return (
    <div className="min-h-screen bg-ariel-light flex" dir="rtl">

      {/* Sidebar (right side in RTL) */}
      <Sidebar
        currentUser={currentUser}
        activeSection={
          activeSection === 'course_workspace' || activeSection === 'lesson_workspace'
            ? 'courses'
            : activeSection
        }
        onNavigate={navigateTo}
        onLogout={handleLogout}
        mobileOpen={mobileNavOpen}
        onMobileClose={() => setMobileNavOpen(false)}
      />

      {/* Main content area (left of sidebar in RTL) */}
      <div className="flex-1 flex flex-col min-w-0 min-h-screen">

        {/* Sticky header */}
        <AppHeader
          currentUser={currentUser}
          activeSection={activeSection}
          onMenuOpen={() => setMobileNavOpen(true)}
          onNavigate={navigateTo}
          notificationCount={unreadNotifications}
        />

        {/* Error banner */}
        {errorMessage && (
          <div className="bg-red-50 border-b border-red-200 text-red-800 px-4 sm:px-6 py-3 text-sm flex-shrink-0">
            <div className="flex items-center justify-between gap-3 max-w-5xl mx-auto">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0" />
                <span>{errorMessage}</span>
              </div>
              <button
                onClick={loadAcademicData}
                className="flex items-center gap-1.5 px-3 py-1 bg-red-100 hover:bg-red-200 text-red-900 rounded-lg text-xs font-bold transition-colors flex-shrink-0"
              >
                <RefreshCw className="w-3 h-3" />
                נסה שוב
              </button>
            </div>
          </div>
        )}

        {/* Page content */}
        <main className="flex-1 overflow-y-auto">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8">

            {/* Data loading spinner */}
            {isLoadingData ? (
              <div className="flex flex-col items-center justify-center py-24 text-slate-500 space-y-3">
                <Loader2 className="w-8 h-8 animate-spin text-ariel-accent" />
                <p className="text-sm font-medium">טוען נתונים אקדמיים מהשרת...</p>
              </div>
            ) : (
              <>
                {activeSection === 'dashboard' && (
                  <DashboardView
                    currentUser={currentUser}
                    courses={courses}
                    lessons={lessons}
                    onNavigate={navigateTo}
                    onOpenCourse={openCourseWorkspace}
                  />
                )}

                {activeSection === 'courses' && (
                  <CoursesView
                    currentUser={currentUser}
                    courses={courses}
                    lessons={lessons}
                    onNavigate={navigateTo}
                    onOpenCourse={(courseId) => openCourseWorkspace(courseId, 'overview', '')}
                  />
                )}

                {activeSection === 'course_workspace' && (() => {
                  const targetCourse = courses.find(c => c.id === selectedCourseId) || courses[0];
                  if (!targetCourse) {
                    return (
                      <CoursesView
                        currentUser={currentUser}
                        courses={courses}
                        lessons={lessons}
                        onNavigate={navigateTo}
                        onOpenCourse={(courseId) => openCourseWorkspace(courseId, 'overview', '')}
                      />
                    );
                  }
                  return (
                    <CourseWorkspaceView
                      currentUser={currentUser}
                      courses={courses}
                      selectedCourse={targetCourse}
                      lessons={lessons}
                      activeTab={workspaceTab}
                      selectedLessonId={selectedLessonId}
                      onSelectCourse={(cid) => openCourseWorkspace(cid, workspaceTab, '')}
                      onSelectTab={(tab) => {
                        setWorkspaceTab(tab);
                        syncUrl('course_workspace', targetCourse.id, tab, selectedLessonId);
                      }}
                      onSelectLesson={(lid) => {
                        setSelectedLessonId(lid);
                        syncUrl('course_workspace', targetCourse.id, workspaceTab, lid, true);
                      }}
                      onOpenLesson={openLessonWorkspace}
                      onNavigate={navigateTo}
                      onRefreshAcademicData={loadAcademicData}
                    />
                  );
                })()}

                {activeSection === 'lesson_workspace' && (() => {
                  const targetLesson =
                    lessons.find((l) => l.id === selectedLessonId) ||
                    lessons.find((l) => l.course_id === selectedCourseId) ||
                    null;
                  const targetCourse =
                    (targetLesson
                      ? courses.find((c) => c.id === targetLesson.course_id)
                      : courses.find((c) => c.id === selectedCourseId)) ||
                    courses[0] ||
                    null;

                  if (!targetCourse || !targetLesson) {
                    return (
                      <CoursesView
                        currentUser={currentUser}
                        courses={courses}
                        lessons={lessons}
                        onNavigate={navigateTo}
                        onOpenCourse={(courseId) => openCourseWorkspace(courseId, 'overview', '')}
                      />
                    );
                  }

                  const courseLessons = lessons.filter((l) => l.course_id === targetCourse.id);
                  return (
                    <LessonWorkspaceView
                      currentUser={currentUser}
                      course={targetCourse}
                      lesson={targetLesson}
                      courseLessons={courseLessons}
                      activeTab={lessonTab}
                      onSelectTab={(tab) => {
                        setLessonTab(tab);
                        syncUrl('lesson_workspace', targetCourse.id, tab, targetLesson.id);
                      }}
                      onSelectLesson={(lid) => openLessonWorkspace(targetCourse.id, lid, lessonTab)}
                      onBackToCourse={() => openCourseWorkspace(targetCourse.id, 'lessons', targetLesson.id)}
                      onNavigate={navigateTo}
                      onRefreshAcademicData={loadAcademicData}
                    />
                  );
                })()}

                {activeSection === 'attendance' && (
                  <AttendanceView
                    currentUser={currentUser}
                    courses={courses}
                    lessons={lessons}
                    onNavigate={setActiveSection}
                  />
                )}

                {activeSection === 'questions' && (
                  <QuestionsView
                    currentUser={currentUser}
                    courses={courses}
                    lessons={lessons}
                    onNavigate={setActiveSection}
                  />
                )}

                {activeSection === 'polls' && (
                  <PollsView
                    currentUser={currentUser}
                    courses={courses}
                    lessons={lessons}
                    onNavigate={setActiveSection}
                  />
                )}

                {/* AI Insights: staff roles only */}
                {activeSection === 'ai_insights' && (
                  ['project_owner', 'administrator', 'lecturer', 'teaching_assistant'].includes(currentUser.active_role) ? (
                    <AiInsightsView onNavigate={setActiveSection} />
                  ) : (
                    <div className="bg-white rounded-2xl border border-slate-200 shadow-card p-10 text-center text-slate-500">
                      <p className="font-semibold">אין גישה לתצוגה זו</p>
                      <p className="text-xs mt-2 text-slate-400">תובנות AI מיועדות לסגל בלבד</p>
                    </div>
                  )
                )}

                {activeSection === 'homework' && (
                  <HomeworkView onNavigate={setActiveSection} />
                )}

                {activeSection === 'notifications' && (
                  <NotificationsView
                    currentUser={currentUser}
                    lessons={lessons}
                    onOpenLesson={openLessonWorkspace}
                    onNavigate={setActiveSection}
                  />
                )}

                {activeSection === 'settings' && (
                  <SettingsView
                    currentUser={currentUser}
                    onNavigate={setActiveSection}
                    onSwitchRole={handleSwitchRole}
                  />
                )}
              </>
            )}
          </div>
        </main>

        {/* Footer */}
        <footer className="flex-shrink-0 bg-white border-t border-slate-200 py-4 px-6 text-center text-xs text-slate-400">
          פלטפורמת הוראה אוניברסיטאית מתקדמת •{' '}
          פותח על ידי שגיא עזוז וליאל אבידור •{' '}
          <bdi>Ariel University © 2026</bdi>
        </footer>
      </div>
    </div>
  );
};
