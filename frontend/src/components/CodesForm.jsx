import {useState} from 'react';
import {classesApi} from '../api/index.js';
import {ErrorAlert, Modal} from './common.jsx';

const BADGE = {ok: 'success', not_found: 'danger', in_class: 'secondary', pending: 'warning', other_class: 'info'};

export default function CodesForm({classId, classCode, mode, onDone, onClose}) {
  const [text, setText] = useState('');
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [conflicts, setConflicts] = useState(null);
  const [busy, setBusy] = useState(false);

  function codes() {
    return text.split('\n').map((s) => s.trim()).filter(Boolean);
  }

  async function check() {
    setError(null);
    try {
      setRows(await classesApi.lookup(classId, codes()));
    } catch (err) {
      setError(err);
    }
  }

  async function submit(move = false) {
    const valid = rows.filter((r) => ['ok', 'other_class', 'pending'].includes(r.status) && !(mode === 'request' && r.status === 'pending'));
    if (!valid.length) {
      setError(new Error('Không có MSSV hợp lệ để gửi'));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const list = valid.map((r) => r.student_code);
      if (mode === 'request') await classesApi.sendRequest(classId, list);
      else await classesApi.addMembers(classId, list, move);
      onDone();
    } catch (err) {
      if (err.code === 'STUDENT_IN_OTHER_CLASS') setConflicts(err.details.conflicts);
      else setError(err);
    } finally {
      setBusy(false);
    }
  }

  const footer = (
    <>
      <button type="button" className="btn btn-outline-secondary" onClick={check} disabled={!text.trim()}>Kiểm tra</button>
      <button type="button" className="btn btn-primary" onClick={() => submit(false)} disabled={!rows || busy}>
        {mode === 'request' ? 'Gửi yêu cầu' : 'Thêm vào lớp'}
      </button>
    </>
  );

  return (
    <Modal title={`Thêm SV vào lớp ${classCode}`} onClose={onClose} footer={footer} size="modal-lg">
      <label className="form-label">Dán danh sách MSSV, mỗi dòng 1 MSSV (không cần gõ tên):</label>
      <textarea className="form-control font-monospace" rows={6} value={text}
                onChange={(e) => { setText(e.target.value); setRows(null); }} placeholder={'2251010001\n2251010002'} />
      {mode === 'request' && <div className="form-text">Cả danh sách được gửi thành 1 yêu cầu, Admin duyệt xong SV mới vào lớp.</div>}
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {rows && (
        <table className="table table-sm mt-3">
          <thead><tr><th>MSSV</th><th>Họ tên</th><th>Tình trạng</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.student_code} className={r.status === 'not_found' ? 'table-danger' : ''}>
                <td>{r.student_code}</td>
                <td>{r.full_name || '—'}</td>
                <td><span className={`badge bg-${BADGE[r.status]}`}>{r.message}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {conflicts && (
        <Modal title="SV đang học lớp khác cùng môn" onClose={() => setConflicts(null)}
               footer={<>
                 <button type="button" className="btn btn-secondary" onClick={() => setConflicts(null)}>Huỷ</button>
                 <button type="button" className="btn btn-primary" onClick={() => { setConflicts(null); submit(true); }}>Chuyển tất cả</button>
               </>}>
          {conflicts.map((c) => (
            <div key={c.user_id || c.student_code}>SV {c.full_name} ({c.student_code}) đang học lớp {c.other_class_code}. Chuyển sang {classCode}?</div>
          ))}
        </Modal>
      )}
    </Modal>
  );
}
