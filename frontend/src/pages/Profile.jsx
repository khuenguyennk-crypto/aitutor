import {useEffect, useState} from 'react';
import {useAuth} from '../AuthContext.jsx';
import {authApi, classesApi} from '../api/index.js';
import {ErrorAlert, Loading} from '../components/common.jsx';

export default function Profile() {
  const {user} = useAuth();
  const [me, setMe] = useState(null);
  const [classes, setClasses] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    authApi.me().then(setMe).catch(setError);
    if (user.role !== 'ADMIN') classesApi.list().then(setClasses).catch(setError);
  }, [user.role]);

  if (!me) return <Loading />;
  return (
    <div style={{maxWidth: 760}}>
      <h4>Thông tin cá nhân</h4>
      <ErrorAlert error={error} />
      <div className="card mb-3">
        <div className="card-body">
          <div><b>Họ tên:</b> {me.full_name}</div>
          {me.role === 'STUDENT' ? <div><b>MSSV:</b> {me.student_code}</div> : <div><b>SĐT:</b> {me.phone || '—'}</div>}
          <div><b>Email:</b> {me.email}</div>
        </div>
      </div>
      {me.role !== 'ADMIN' && (
        <>
          <h5>{me.role === 'STUDENT' ? 'Các môn đã đăng ký học' : 'Các lớp đang dạy / đã dạy'}</h5>
          <table className="table table-sm bg-white">
            <thead><tr><th>Môn</th><th>Lớp</th><th>Học kỳ</th><th>Trạng thái</th></tr></thead>
            <tbody>
              {classes.map((c) => (
                <tr key={c.class_id}>
                  <td>{c.course_code} – {c.course_name}</td>
                  <td>{c.code}</td>
                  <td>{c.semester}</td>
                  <td>{c.status === 'ACTIVE' ? (me.role === 'STUDENT' ? 'Đang học' : 'Đang dạy') : 'Đã kết thúc'}</td>
                </tr>
              ))}
              {!classes.length && <tr><td colSpan={4} className="text-muted">Chưa có lớp nào.</td></tr>}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
