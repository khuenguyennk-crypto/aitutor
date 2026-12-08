import {useCallback, useEffect, useState} from 'react';
import {NavLink, Outlet, useLocation, useNavigate} from 'react-router-dom';
import {BookOpen, CalendarDays, CircleUser, ClipboardList, LogOut, Menu, MessageSquare, Settings, UserRound} from 'lucide-react';
import {useAuth} from '../AuthContext.jsx';
import {requestsApi} from '../api/index.js';
import {useAutoRefresh} from './common.jsx';

const ROLE_NAMES = {ADMIN: 'Admin', TEACHER: 'Giáo viên', STUDENT: 'Sinh viên'};

export default function Layout() {
  const {user, logout} = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [showSidebar, setShowSidebar] = useState(true);
  const [showMenu, setShowMenu] = useState(false);
  const [pending, setPending] = useState(0);

  const loadPending = useCallback(() => {
    if (user.role !== 'ADMIN') return;
    requestsApi.count().then((d) => setPending(d.count)).catch(() => {});
  }, [user.role]);
  useEffect(() => {
    loadPending();
  }, [loadPending, location.pathname]);
  useAutoRefresh(loadPending);
  useEffect(() => {
    window.addEventListener('aitutor:pending-changed', loadPending);
    return () => window.removeEventListener('aitutor:pending-changed', loadPending);
  }, [loadPending]);

  useEffect(() => setShowMenu(false), [location.pathname]);

  const link = ({isActive}) => `nav-link${isActive ? ' active' : ''}`;

  return (
    <>
      <nav className="topbar navbar px-3">
        <div className="container-fluid">
          <div className="row w-100 align-items-center g-0">
            <div className="col-2">
              <button type="button" className="btn topbar-btn" onClick={() => setShowSidebar(!showSidebar)} aria-label="Ẩn/hiện sidebar">
                <Menu size={20} />
              </button>
            </div>
            <div className="col-2 brand-logo">AI Tutor</div>
            <div className="col-7" />
            <div className="col-1 text-end position-relative">
              <button type="button" className="btn topbar-btn rounded-circle p-1" onClick={() => setShowMenu(!showMenu)} aria-label="Tài khoản">
                {user.avatar_url ? <img src={user.avatar_url} alt="" width="32" height="32" className="rounded-circle" /> : <CircleUser size={28} />}
              </button>
              {showMenu && (
                <div className="dropdown-menu dropdown-menu-end show" style={{right: 0, left: 'auto'}}>
                  <div className="px-3 py-2 small text-muted">
                    <div className="fw-semibold text-dark">{user.full_name}</div>
                    {ROLE_NAMES[user.role]}
                  </div>
                  <button type="button" className="dropdown-item" onClick={() => navigate('/profile')}>
                    <UserRound size={16} className="me-2" />Thông tin cá nhân
                  </button>
                  <button type="button" className="dropdown-item" onClick={logout}>
                    <LogOut size={16} className="me-2" />Đăng xuất
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </nav>

      <div className="app-body">
        <aside className={`sidebar${showSidebar ? '' : ' hidden'}`}>
          <nav className="nav flex-column gap-1">
            <div className="nav-link text-muted"><MessageSquare size={18} />Chatbot</div>
            <NavLink to="/chat" end className={(p) => `${link(p)} sub`}>Tạo chat mới</NavLink>
            <NavLink to="/chat/history" className={(p) => `${link(p)} sub`}>Lịch sử chat</NavLink>
            <NavLink to="/documents" className={link}><BookOpen size={18} />Tài liệu</NavLink>
            <NavLink to="/quizzes" className={link}><ClipboardList size={18} />Quiz</NavLink>
            {user.role !== 'STUDENT' && (
              <NavLink to={pending > 0 ? '/manage?tab=requests' : '/manage'} className={link}>
                <Settings size={18} />Quản lý
                {pending > 0 && <span className="badge bg-danger ms-auto">{pending}</span>}
              </NavLink>
            )}
            <NavLink to="/exams" className={link}><CalendarDays size={18} />Lịch thi</NavLink>
          </nav>
        </aside>
        <main className="content">
          <Outlet context={{pending}} />
        </main>
      </div>
    </>
  );
}
