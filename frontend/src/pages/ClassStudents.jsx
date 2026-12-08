import {useCallback, useEffect, useState} from 'react';
import {useParams} from 'react-router-dom';
import {useAuth} from '../AuthContext.jsx';
import {classesApi, importPaths} from '../api/index.js';
import CodesForm from '../components/CodesForm.jsx';
import {BackButton, ErrorAlert, ImportButtons, Loading, Modal, formatDate, useAutoRefresh} from '../components/common.jsx';

const STATUS = {PENDING: ['warning', 'Chờ duyệt'], APPROVED: ['success', 'Đã duyệt'], REJECTED: ['danger', 'Từ chối']};

export default function ClassStudents() {
  const {classId} = useParams();
  const {user} = useAuth();
  const isAdmin = user.role === 'ADMIN';
  const [cls, setCls] = useState(null);
  const [sameCourse, setSameCourse] = useState([]);
  const [members, setMembers] = useState(null);
  const [requests, setRequests] = useState([]);
  const [adding, setAdding] = useState(false);
  const [moving, setMoving] = useState(null);
  const [target, setTarget] = useState('');
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    classesApi.members(classId).then(setMembers).catch(setError);
    classesApi.requests(classId).then(setRequests).catch(() => {});
  }, [classId]);
  useAutoRefresh(load);

  useEffect(() => {
    classesApi.list().then((list) => {
      const found = list.find((c) => String(c.class_id) === classId);
      setCls(found);
      if (found) setSameCourse(list.filter((c) => c.course_id === found.course_id && c.class_id !== found.class_id && c.status === 'ACTIVE'));
    }).catch(setError);
    load();
  }, [classId, load]);

  async function move() {
    try {
      await classesApi.moveMember(classId, moving.student_id, Number(target));
      setMoving(null);
      load();
    } catch (err) {
      setError(err);
    }
  }

  async function remove(m) {
    if (!window.confirm(`Gỡ ${m.full_name} khỏi lớp? (SV không học môn này nữa)`)) return;
    try {
      await classesApi.removeMember(classId, m.student_id);
      load();
    } catch (err) {
      setError(err);
    }
  }

  if (!cls) return error ? <ErrorAlert error={error} /> : <Loading />;
  const active = cls.status === 'ACTIVE';

  return (
    <div>
      <BackButton>Quay lại</BackButton>
      <div className="d-flex align-items-center gap-2 mb-3">
        <h4 className="mb-0 me-auto">Lớp {cls.code} – {cls.course_name} {!active && <span className="badge bg-secondary">Đã kết thúc</span>}</h4>
        {isAdmin && active && <ImportButtons paths={importPaths.members(classId)} onDone={load} />}
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!members ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>MSSV</th><th>Họ tên</th><th>Email</th>{isAdmin && <th className="text-end">Thao tác</th>}</tr></thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.student_id}>
                <td>{m.student_code}</td><td>{m.full_name}</td><td>{m.email}</td>
                {isAdmin && (
                  <td className="text-end">
                    <button type="button" className="btn btn-sm btn-outline-primary me-1" onClick={() => { setMoving(m); setTarget(''); }}>Chuyển lớp</button>
                    <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => remove(m)}>Gỡ</button>
                  </td>
                )}
              </tr>
            ))}
            {!members.length && <tr><td colSpan={4} className="text-muted">Lớp chưa có SV.</td></tr>}
          </tbody>
        </table>
      )}
      {active && <button type="button" className="btn btn-primary" onClick={() => setAdding(true)}>Thêm SV</button>}

      {!isAdmin && (
        <div className="mt-4">
          <h5>Yêu cầu đã gửi</h5>
          {!requests.length && <div className="text-muted">Chưa gửi yêu cầu nào.</div>}
          {requests.map((r) => (
            <div className="card mb-2" key={r.request_id}>
              <div className="card-body py-2">
                <div className="small text-muted">Gửi ngày {formatDate(r.created_at)} bởi {r.requested_by_name}</div>
                {r.items.map((i) => (
                  <div key={i.item_id}>
                    {i.student_code} – {i.full_name} <span className={`badge bg-${STATUS[i.status][0]}`}>{STATUS[i.status][1]}</span>
                    {i.reject_reason && <span className="small text-danger"> ({i.reject_reason})</span>}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {adding && (
        <CodesForm classId={classId} classCode={cls.code} mode={isAdmin ? 'add' : 'request'}
                   onClose={() => setAdding(false)} onDone={() => { setAdding(false); load(); }} />
      )}
      {moving && (
        <Modal title={`Chuyển lớp cho ${moving.full_name}`} onClose={() => setMoving(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!target} onClick={move}>Chuyển</button>}>
          <select className="form-select" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">-- Chọn lớp đích (cùng môn, đang hoạt động) --</option>
            {sameCourse.map((c) => <option key={c.class_id} value={c.class_id}>{c.code} – {c.teacher_name}</option>)}
          </select>
          <div className="form-text">Bài làm quiz ở lớp cũ vẫn được giữ.</div>
        </Modal>
      )}
    </div>
  );
}
