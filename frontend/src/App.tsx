import React, { Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';

// ── Pages: Public ─────────────────────────────────────────────────────────────
import LandingPage       from '@/pages/LandingPage';
import LoginPage         from '@/pages/LoginPage';
import LoginStudentPage  from '@/pages/LoginStudentPage';
import AccessPage        from '@/pages/AccessPage';

// ── Pages: Student ────────────────────────────────────────────────────────────
import StudentDashboard  from '@/pages/student/StudentDashboard';
import ResoomsPage       from '@/pages/student/ResoomsPage';
import QuizPage          from '@/pages/student/QuizPage';
import ExercisesPage     from '@/pages/student/ExercisesPage';
import NeuralMapPageS    from '@/pages/student/NeuralMapPage';
import ResoclassesPageS  from '@/pages/student/ResoclassesPage';
import JoinResoclassPage from '@/pages/student/JoinResoclassPage';
import NewResoroomPage   from '@/pages/student/NewResoroomPage';

// ── Pages: Teacher (lazy — ForceGraph3D is heavy) ────────────────────────────
const TeacherDashboard  = React.lazy(() => import('@/pages/teacher/TeacherDashboard'));
const GeneratePage      = React.lazy(() => import('@/pages/teacher/GeneratePage'));
const NeuralMapPageT    = React.lazy(() => import('@/pages/teacher/NeuralMapPage'));
const StatisticsPage    = React.lazy(() => import('@/pages/teacher/StatisticsPage'));
const ResoclassesPageT  = React.lazy(() => import('@/pages/teacher/ResoclassesPage'));
const NewResoclassPage  = React.lazy(() => import('@/pages/teacher/NewResoclassPage'));

// ── Loading Spinner (used by Suspense) ────────────────────────────────────────
function LoadingSpinner() {
  return (
    <div className="flex h-screen w-full items-center justify-center bg-surface">
      <div className="w-10 h-10 border-2 border-primary/20 border-t-primary rounded-full animate-spin" />
    </div>
  );
}

export default function App() {
  return (
    <Suspense fallback={<LoadingSpinner />}>
      <Routes>
        {/* Public */}
        <Route path="/"              element={<LandingPage />} />
        <Route path="/login"         element={<LoginPage />} />
        <Route path="/login-student" element={<LoginStudentPage />} />
        <Route path="/access"        element={<AccessPage />} />

        {/* Student */}
        <Route path="/student"                     element={<StudentDashboard />} />
        <Route path="/student/new-resoroom"        element={<NewResoroomPage />} />
        <Route path="/student/resorooms/:id"       element={<ResoomsPage />} />
        <Route path="/student/quiz"                element={<QuizPage />} />
        <Route path="/student/exercises"           element={<ExercisesPage />} />
        <Route path="/student/neural-map"          element={<NeuralMapPageS />} />
        <Route path="/student/resoclasses"         element={<ResoclassesPageS />} />
        <Route path="/student/resoclasses/*"       element={<ResoclassesPageS />} />
        <Route path="/student/join-resoclass"      element={<JoinResoclassPage />} />

        {/* Teacher */}
        <Route path="/teacher"                element={<TeacherDashboard />} />
        <Route path="/teacher/generate"       element={<GeneratePage />} />
        <Route path="/teacher/neural-map"     element={<NeuralMapPageT />} />
        <Route path="/teacher/statistics"     element={<StatisticsPage />} />
        <Route path="/teacher/resoclasses"    element={<ResoclassesPageT />} />
        <Route path="/teacher/resoclasses/*"  element={<ResoclassesPageT />} />
        <Route path="/teacher/new-resoclass"  element={<NewResoclassPage />} />

        {/* Catch-all */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
