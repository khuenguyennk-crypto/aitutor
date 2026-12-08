import {useCallback, useEffect, useState} from 'react';
import {useParams} from 'react-router-dom';
import {classesApi, coursesApi, examsApi} from '../api/index.js';
import {BackButton, ClassPicker, DateInput, ErrorAlert, Loading, Modal, formatDate} from '../components/common.jsx';

function SessionForm({periodId, session, courses, onClose, onSaved}) {
  const [date, setDate] = useState(session ? session.exam_date : '');
  const [courseIds, setCourseIds] = useState(session ? [...new Set(session.classes.map((c) => c.course_id))] : []);
  const [classIds, setClassIds] = useState(session ? session.classes.map((c) => c.class_id) : []);
  const [classes, setClasses] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all(courseIds.map((id) => classesApi.list(id)))
      .then((lists) => setClasses(lists.flat()))
      .catch(setError);
  }, [courseIds]);

  function toggleCourse(id) {
    setCourseIds(courseIds.includes(id) ? courseIds.filter((x) => x !== id) : [...courseIds, id]);
  }

  async function save() {
    const valid = classIds.filter((id) => classes.some((c) => c.class_id === id));
    try {
      if (session) await examsApi.updateSession(session.session_id, {exam_date: date, class_ids: valid, course_ids: courseIds});
      else await examsApi.createSession({period: Number(periodId), exam_date: date, class_ids: valid, course_ids: courseIds});
      onSaved();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <Modal title={session ? 'Sửa đợt thi' : 'Thêm đợt thi'} onClose={onClose} size="modal-lg"
           footer={<button type="button" className="btn btn-primary" disabled={!date || !classIds.length} onClick={save}>Lưu</button>}>
      <ErrorAlert error={error} />
      <label className="form-label" htmlFor="exam-date">Ngày thi</label>
      <DateInput id="exam-date" className="mb-3" value={date} onChange={setDate} />
      <label className="form-label">Chọn môn</label>
      <div className="d-flex flex-wrap gap-3 mb-3">
        {courses.map((c) => (
          <label key={c.course_id} className="form-check">
            <input type="checkbox" className="form-check-input" checked={courseIds.includes(c.course_id)} onChange={() => toggleCourse(c.course_id)} />
            <span className="form-check-label">{c.code}</span>
          </label>
        ))}
      </div>
      <label className="form-label">Gắn lớp (nguyên lớp thi cùng ngày)</label>
      {courseIds.length === 0 ? (
        <div className="text-muted small">Chọn môn để hiện danh sách lớp.</div>
      ) : (
        <ClassPicker classes={classes} selected={classIds} onChange={setClassIds}
                     empty="Hiện nay môn học này chưa có lớp nào đang hoạt động." />
      )}
    </Modal>
  );
}

export default function ExamSessions() {
  const {periodId} = useParams();
  const [sessions, setSessions] = useState(null);
  const [courses, setCourses] = useState([]);
  const [filter, setFilter] = useState('');
  const [editing, setEditing] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    examsApi.sessions(periodId, filter).then(setSessions).catch(setError);
  }, [periodId, filter]);
  useEffect(load, [load]);
  useEffect(() => {
    coursesApi.list().then(setCourses).catch(setError);
  }, []);

  async function remove(s) {
    if (!window.confirm('Xoá đợt thi này?')) return;
    try {
      await examsApi.removeSession(s.session_id);
      load();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <BackButton to="/exams">Lịch thi</BackButton>
      <div className="d-flex gap-2 align-items-center mb-3">
        <h4 className="mb-0 me-auto">Đợt thi của kỳ</h4>
        <select className="form-select w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Tất cả môn</option>
          {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
        </select>
        <button type="button" className="btn btn-primary" onClick={() => setEditing('new')}>Thêm đợt thi</button>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!sessions ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>Ngày thi</th><th>Môn – lớp</th><th /></tr></thead>
          <tbody>
            {sessions.map((s) => (
              <tr key={s.session_id}>
                <td>{formatDate(s.exam_date)}</td>
                <td>{s.classes.map((c) => `${c.course_code} – ${c.class_code}`).join(', ')}</td>
                <td className="text-end">
                  <button type="button" className="btn btn-sm btn-outline-primary me-1" onClick={() => setEditing(s)}>Sửa</button>
                  <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => remove(s)}>Xoá</button>
                </td>
              </tr>
            ))}
            {!sessions.length && <tr><td colSpan={3} className="text-muted">Chưa có đợt thi nào.</td></tr>}
          </tbody>
        </table>
      )}
      {editing && (
        <SessionForm periodId={periodId} session={editing === 'new' ? null : editing} courses={courses}
                     onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />
      )}
    </div>
  );
}
