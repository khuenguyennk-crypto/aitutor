import {useEffect, useRef, useState} from 'react';
import {Navigate} from 'react-router-dom';
import {useAuth} from '../AuthContext.jsx';
import {ErrorAlert} from '../components/common.jsx';

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;

export default function Login() {
  const {user, loginWithGoogle} = useAuth();
  const buttonRef = useRef(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (user) return undefined;
    const timer = setInterval(() => {
      if (!window.google || !window.google.accounts || !buttonRef.current) return;
      clearInterval(timer);
      window.google.accounts.id.initialize({
        client_id: CLIENT_ID,
        callback: (response) => {
          setError(null);
          loginWithGoogle(response.credential).catch(setError);
        },
      });
      window.google.accounts.id.renderButton(buttonRef.current, {theme: 'outline', size: 'large', text: 'signin_with'});
    }, 200);
    return () => clearInterval(timer);
  }, [user, loginWithGoogle]);

  if (user) return <Navigate to="/chat" replace />;

  return (
    <div className="d-flex align-items-center justify-content-center" style={{minHeight: '100vh'}}>
      <div className="card shadow-sm" style={{width: 420}}>
        <div className="card-body px-4 py-5 text-center">
          <h3 className="text-primary fw-bold">AI Tutor</h3>
          <p className="text-muted mb-5">Trợ lý học tập theo môn học</p>
          <ErrorAlert error={error} />
          {!CLIENT_ID && <div className="alert alert-warning">Chưa cấu hình GOOGLE_CLIENT_ID.</div>}
          <div className="d-flex justify-content-center" ref={buttonRef} />
        </div>
      </div>
    </div>
  );
}
