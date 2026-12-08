import {Navigate, Outlet, Route, Routes} from 'react-router-dom';
import {useAuth} from './AuthContext.jsx';
import Layout from './components/Layout.jsx';
import Chat from './pages/Chat.jsx';
import ChatHistory from './pages/ChatHistory.jsx';
import ClassStudents from './pages/ClassStudents.jsx';
import Documents from './pages/Documents.jsx';
import ExamSessions from './pages/ExamSessions.jsx';
import Exams from './pages/Exams.jsx';
import Login from './pages/Login.jsx';
import Manage from './pages/Manage.jsx';
import Profile from './pages/Profile.jsx';
import QuizEditor from './pages/QuizEditor.jsx';
import QuizResults from './pages/QuizResults.jsx';
import QuizTake from './pages/QuizTake.jsx';
import Quizzes from './pages/Quizzes.jsx';
import Requests from './pages/Requests.jsx';

function Protected() {
  const {user, loading} = useAuth();
  if (loading) return <div className="p-5 text-center text-muted">Đang kiểm tra phiên đăng nhập...</div>;
  if (!user) return <Navigate to="/login" replace />;
  return <Outlet />;
}

function OnlyRoles({roles}) {
  const {user} = useAuth();
  if (!roles.includes(user.role)) return <Navigate to="/chat" replace />;
  return <Outlet />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Protected />}>
        <Route element={<Layout />}>
          <Route path="/chat" element={<Chat />} />
          <Route path="/chat/history" element={<ChatHistory />} />
          <Route path="/chat/:conversationId" element={<Chat />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/quizzes" element={<Quizzes />} />
          <Route path="/quizzes/:quizId/take" element={<QuizTake />} />
          <Route path="/quizzes/attempts/:attemptId" element={<QuizTake />} />
          <Route path="/exams" element={<Exams />} />
          <Route element={<OnlyRoles roles={['TEACHER', 'ADMIN']} />}>
            <Route path="/quizzes/:quizId/edit" element={<QuizEditor />} />
            <Route path="/quizzes/:quizId/results" element={<QuizResults />} />
            <Route path="/manage" element={<Manage />} />
            <Route path="/manage/classes/:classId" element={<ClassStudents />} />
          </Route>
          <Route element={<OnlyRoles roles={['ADMIN']} />}>
            <Route path="/manage/requests" element={<Requests />} />
            <Route path="/exams/:periodId/sessions" element={<ExamSessions />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
  );
}
