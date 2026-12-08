import {useCallback, useEffect, useState} from 'react';
import {coursesApi, requestsApi} from '../api/index.js';
import {ErrorAlert, Loading, Modal, formatDate, notifyPendingChanged, useAutoRefresh} from '../components/common.jsx';

export default function Requests() {
  const [rows, setRows] = useState(null);
  const [courses, setCourses] = useState([]);
  const [course, setCourse] = useState('');
  const [selected, setSelected] = useState([]);
  const [conflicts, setConflicts] = useState(null);
  const [pendingIds, setPendingIds] = useState([]);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    requestsApi.list({course}).then((list) => {
      setRows(list);
      const stillPendingIds = [];
      for (const row of list) {
        stillPendingIds.push(row.item_id);
      }
      setSelected((previous) => previous.filter((id) => stillPendingIds.includes(id)));
    }).catch(setError);
  }, [course]);
  useEffect(load, [load]);
  useAutoRefresh(load);
  useEffect(() => {
    coursesApi.list().then(setCourses).catch(() => {});
  }, []);

  async function approve(ids, move = false) {
    if (!ids.length) return;
    try {
      await requestsApi.approve(ids, move);
      setConflicts(null);
      load();
      notifyPendingChanged();
    } catch (err) {
      if (err.code === 'STUDENT_IN_OTHER_CLASS') {
        setPendingIds(ids);
        setConflicts(err.details.conflicts);
      } else {
        setError(err);
        if (err.code === 'ALREADY_DECIDED') {
          load();
          notifyPendingChanged();
        }
      }
    }
  }

  async function reject(ids) {
    const reason = window.prompt('Lý do từ chối:');
    if (!reason || !reason.trim()) return;
    try {
      await requestsApi.reject(ids, reason);
      load();
      notifyPendingChanged();
    } catch (err) {
      setError(err);
      if (err.code === 'ALREADY_DECIDED') {
        load();
        notifyPendingChanged();
      }
    }
  }

  function toggle(id) {
    setSelected(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  }

  return (
    <div>
      <div className="d-flex gap-2 align-items-center mb-3">
        <h4 className="mb-0 me-auto">Yêu cầu chờ duyệt</h4>
        <select className="form-select w-auto" value={course} onChange={(e) => setCourse(e.target.value)}>
          <option value="">Tất cả môn</option>
          {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
        </select>
        <button type="button" className="btn btn-outline-primary" disabled={!selected.length} onClick={() => approve(selected)}>Duyệt các dòng đã chọn</button>
        <button type="button" className="btn btn-primary" disabled={!rows || !rows.length} onClick={() => approve(rows.map((r) => r.item_id))}>Duyệt tất cả</button>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!rows ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th /><th>Lớp</th><th>Môn</th><th>GV gửi</th><th>MSSV</th><th>Họ tên</th><th>Ngày gửi</th><th /></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.item_id}>
                <td><input type="checkbox" className="form-check-input" checked={selected.includes(r.item_id)} onChange={() => toggle(r.item_id)} /></td>
                <td>{r.class_code}</td><td>{r.course_name}</td><td>{r.requested_by_name}</td>
                <td>{r.student_code}</td><td>{r.full_name}</td><td>{formatDate(r.created_at)}</td>
                <td className="text-end text-nowrap">
                  <button type="button" className="btn btn-sm btn-success me-1" onClick={() => approve([r.item_id])}>Duyệt</button>
                  <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => reject([r.item_id])}>Từ chối</button>
                </td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={8} className="text-muted">Không có yêu cầu nào đang chờ.</td></tr>}
          </tbody>
        </table>
      )}
      {conflicts && (
        <Modal title="SV đang học lớp khác cùng môn" onClose={() => setConflicts(null)}
               footer={<>
                 <button type="button" className="btn btn-secondary" onClick={() => setConflicts(null)}>Huỷ</button>
                 <button type="button" className="btn btn-primary" onClick={() => approve(pendingIds, true)}>Chuyển tất cả</button>
               </>}>
          {conflicts.map((c) => (
            <div key={c.item_id}>SV {c.full_name} ({c.student_code}) đang học lớp {c.other_class_code}. Chuyển sang {c.class_code}?</div>
          ))}
        </Modal>
      )}
    </div>
  );
}
