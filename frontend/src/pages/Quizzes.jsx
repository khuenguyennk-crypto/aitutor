import {useCallback, useEffect, useRef, useState} from 'react';
import {useNavigate, useSearchParams} from 'react-router-dom';
import {useAuth} from '../AuthContext.jsx';
import {classesApi, coursesApi, quizzesApi} from '../api/index.js';
import {BackButton, ClassPicker, ErrorAlert, FolderGrid, Loading, Modal} from '../components/common.jsx';

function GenerateModal({body, onDone, onClose}) {
  const [step, setStep] = useState('Đang bắt đầu…');
  const [progress, setProgress] = useState({done: 0, total: body.num_questions});
  const [error, setError] = useState(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    let finished = false;
    quizzesApi.generate(body, (event, data) => {
      if (event === 'status') {
        setStep(data.step);
        if (data.total) setProgress({done: data.done, total: data.total});
      }
      if (event === 'done') {
        finished = true;
        onDone(data);
      }
      if (event === 'error') setError(new Error(data.message));
    }).catch(setError).finally(() => {
      if (!finished) setStep('');
    });
  }, [body, onDone]);

  const percent = progress.total ? Math.round((100 * progress.done) / progress.total) : 0;
  return (
    <Modal title="Đang tạo quiz" onClose={onClose}>
      <ErrorAlert error={error} />
      {!error && (
        <>
          <div className="mb-2">{step}</div>
          <div className="progress"><div className="progress-bar" style={{width: `${percent}%`}}>{progress.done}/{progress.total}</div></div>
        </>
      )}
    </Modal>
  );
}

function NumInput({value, onChange}) {
  return (
    <input type="number" className="form-control" min={5} max={20} value={value}
           onChange={(e) => onChange(Math.max(5, Math.min(20, Number(e.target.value) || 5)))} />
  );
}

function StudentPractice({courses}) {
  const navigate = useNavigate();
  const [quizzes, setQuizzes] = useState(null);
  const [filter, setFilter] = useState('');
  const [form, setForm] = useState(null);
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    quizzesApi.list({kind: 'PRACTICE', course: filter}).then(setQuizzes).catch(setError);
  }, [filter]);
  useEffect(load, [load]);

  const onDone = useCallback(() => {
    setJob(null);
    load();
  }, [load]);

  async function remove(id) {
    if (!window.confirm('Xoá quiz tự ôn này?')) return;
    try {
      await quizzesApi.remove(id);
      load();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <div className="d-flex gap-2 mb-3">
        <select className="form-select w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Tất cả môn</option>
          {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
        </select>
        <button type="button" className="btn btn-primary ms-auto" onClick={() => setForm({course: '', scope: '', num: 10})}>Tạo bài ôn tập</button>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!quizzes ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>Tên quiz</th><th>Môn</th><th>Số câu</th><th>Trạng thái</th><th>Điểm cao nhất</th><th /></tr></thead>
          <tbody>
            {quizzes.map((q) => (
              <tr key={q.quiz_id}>
                <td>{q.title}</td>
                <td>{(courses.find((c) => c.course_id === q.course_id) || {}).name}</td>
                <td>{q.question_count}</td>
                <td>{q.my_status}</td>
                <td>{q.best_score ?? '—'}</td>
                <td className="text-end">
                  <button type="button" className="btn btn-sm btn-success me-1" onClick={() => navigate(`/quizzes/${q.quiz_id}/take`)}>Làm bài</button>
                  <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => remove(q.quiz_id)}>Xoá</button>
                </td>
              </tr>
            ))}
            {!quizzes.length && <tr><td colSpan={6} className="text-muted">Chưa có quiz tự ôn nào.</td></tr>}
          </tbody>
        </table>
      )}
      {form && (
        <Modal title="Tạo bài ôn tập" onClose={() => setForm(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!form.course || !form.scope.trim()}
                               onClick={() => { setJob({course: Number(form.course), scope: form.scope, num_questions: form.num}); setForm(null); }}>Tạo</button>}>
          <label className="form-label">Môn</label>
          <select className="form-select mb-2" value={form.course} onChange={(e) => setForm({...form, course: e.target.value})}>
            <option value="">-- Chọn môn --</option>
            {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
          </select>
          <label className="form-label">Phạm vi</label>
          <input className="form-control mb-2" placeholder="vd: chương 2" value={form.scope} onChange={(e) => setForm({...form, scope: e.target.value})} />
          <label className="form-label">Số câu (5–20)</label>
          <NumInput value={form.num} onChange={(num) => setForm({...form, num})} />
        </Modal>
      )}
      {job && <GenerateModal body={job} onDone={onDone} onClose={() => { setJob(null); load(); }} />}
    </div>
  );
}

function StudentAssigned({courses}) {
  const navigate = useNavigate();
  const [quizzes, setQuizzes] = useState(null);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState(null);

  useEffect(() => {
    quizzesApi.list({kind: 'TEACHER', course: filter}).then(setQuizzes).catch(setError);
  }, [filter]);

  return (
    <div>
      <select className="form-select w-auto mb-3" value={filter} onChange={(e) => setFilter(e.target.value)}>
        <option value="">Tất cả môn</option>
        {courses.filter((c) => c.is_mine).map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
      </select>
      <ErrorAlert error={error} />
      {!quizzes ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>Tên quiz</th><th>Môn</th><th>Số câu</th><th>Trạng thái</th><th>Điểm cao nhất</th><th /></tr></thead>
          <tbody>
            {quizzes.map((q) => (
              <tr key={q.quiz_id}>
                <td>{q.title}<div className="small text-muted">GV: {q.created_by_name}</div></td>
                <td>{(courses.find((c) => c.course_id === q.course_id) || {}).name}</td>
                <td>{q.question_count}</td>
                <td>{q.my_status}</td>
                <td>{q.best_score ?? '—'}</td>
                <td className="text-end"><button type="button" className="btn btn-sm btn-success" onClick={() => navigate(`/quizzes/${q.quiz_id}/take`)}>Làm bài</button></td>
              </tr>
            ))}
            {!quizzes.length && <tr><td colSpan={6} className="text-muted">Chưa có bài tập nào.</td></tr>}
          </tbody>
        </table>
      )}
    </div>
  );
}

function StudentQuizzes() {
  const [tab, setTab] = useState('practice');
  const [courses, setCourses] = useState([]);
  useEffect(() => {
    coursesApi.list().then(setCourses).catch(() => {});
  }, []);
  return (
    <div>
      <h4>Quiz</h4>
      <ul className="nav nav-tabs mb-3">
        <li className="nav-item"><button type="button" className={`nav-link ${tab === 'practice' ? 'active' : ''}`} onClick={() => setTab('practice')}>Tự học</button></li>
        <li className="nav-item"><button type="button" className={`nav-link ${tab === 'assigned' ? 'active' : ''}`} onClick={() => setTab('assigned')}>Bài tập</button></li>
      </ul>
      {tab === 'practice' ? <StudentPractice courses={courses} /> : <StudentAssigned courses={courses} />}
    </div>
  );
}

export function QuizShareModal({quiz, onClose, onSaved}) {
  const [myClasses, setMyClasses] = useState([]);
  const [isPublic, setIsPublic] = useState(quiz.is_public);
  const [selected, setSelected] = useState(quiz.classes.map((c) => c.class_id));
  const [error, setError] = useState(null);

  useEffect(() => {
    classesApi.list(quiz.course_id).then(setMyClasses).catch(setError);
  }, [quiz.course_id]);

  const mine = new Set(myClasses.map((c) => c.class_id));
  const pickable = myClasses.filter((c) => c.status === 'ACTIVE' || selected.includes(c.class_id));
  const others = quiz.classes.filter((c) => !mine.has(c.class_id));
  const partial = quiz.manage === 'PARTIAL';

  async function save(confirm = false) {
    try {
      await quizzesApi.sharing(quiz.quiz_id, isPublic, selected, confirm);
      onSaved();
    } catch (err) {
      if (err.code === 'HAS_ATTEMPTS' && window.confirm(err.message)) save(true);
      else setError(err);
    }
  }

  return (
    <Modal title={`Public / lớp: ${quiz.title}`} onClose={onClose}
           footer={<button type="button" className="btn btn-primary" onClick={() => save(false)}>Lưu</button>}>
      <ErrorAlert error={error} />
      {partial && <div className="alert alert-info small">Quiz còn gắn lớp của GV khác: bạn chỉ gỡ được lớp mình và xem kết quả lớp mình.</div>}
      <div className="form-check form-switch mb-3">
        <input className="form-check-input" type="checkbox" id="qpub" checked={isPublic} disabled={partial} onChange={(e) => setIsPublic(e.target.checked)} />
        <label className="form-check-label" htmlFor="qpub">Public (SV các lớp được chọn thấy và làm được)</label>
      </div>
      <ClassPicker classes={pickable} selected={selected} onChange={setSelected} />
      {others.length > 0 && <div className="small text-muted mt-2">Lớp của GV khác (giữ nguyên): {others.map((c) => c.code).join(', ')}</div>}
    </Modal>
  );
}

function CourseQuizzes({course, isAdmin, onBack}) {
  const navigate = useNavigate();
  const [quizzes, setQuizzes] = useState(null);
  const [myClasses, setMyClasses] = useState([]);
  const [manual, setManual] = useState(null);
  const [aiForm, setAiForm] = useState(null);
  const [job, setJob] = useState(null);
  const [sharing, setSharing] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    quizzesApi.list({course: course.course_id, kind: 'TEACHER'}).then(setQuizzes).catch(setError);
  }, [course.course_id]);
  useEffect(load, [load]);
  useEffect(() => {
    if (!isAdmin) classesApi.list(course.course_id).then((l) => setMyClasses(l.filter((c) => c.status === 'ACTIVE'))).catch(setError);
  }, [course.course_id, isAdmin]);

  const onGenerated = useCallback((data) => {
    setJob(null);
    navigate(`/quizzes/${data.quiz_id}/edit`);
  }, [navigate]);

  async function createManual() {
    try {
      const q = await quizzesApi.create({course: course.course_id, title: manual.title, scope: manual.scope});
      navigate(`/quizzes/${q.quiz_id}/edit`);
    } catch (err) {
      setError(err);
    }
  }

  async function remove(id) {
    if (!window.confirm('Xoá quiz này? Mọi kết quả làm bài sẽ bị xoá.')) return;
    try {
      await quizzesApi.remove(id);
      load();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <BackButton onClick={onBack}>Danh sách môn</BackButton>
      <div className="d-flex align-items-center gap-2 mb-3">
        <h5 className="mb-0 me-auto">{course.code} – {course.name}</h5>
        {!isAdmin && (
          <>
            <button type="button" className="btn btn-outline-primary" onClick={() => setManual({title: '', scope: ''})}>Tạo quiz</button>
            <button type="button" className="btn btn-primary" onClick={() => setAiForm({title: '', scope: '', num: 10, classes: []})}>AI soạn bản nháp</button>
          </>
        )}
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!quizzes ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>Tên quiz</th><th>Số câu</th><th>Lớp</th><th>Trạng thái</th><th /></tr></thead>
          <tbody>
            {quizzes.map((q) => (
              <tr key={q.quiz_id}>
                <td>{q.title}<div className="small text-muted">GV soạn: {q.created_by_name}</div></td>
                <td>{q.question_count}</td>
                <td>{q.classes.map((c) => c.code).join(', ') || '—'}</td>
                <td><span className={`badge ${q.is_public ? 'bg-success' : 'bg-secondary'}`}>{q.is_public ? 'Public' : 'Nháp'}</span></td>
                <td className="text-end text-nowrap">
                  {q.manage === 'FULL' && !isAdmin && <button type="button" className="btn btn-sm btn-outline-primary me-1" onClick={() => navigate(`/quizzes/${q.quiz_id}/edit`)}>Sửa</button>}
                  {!isAdmin && q.manage !== 'NONE' && <button type="button" className="btn btn-sm btn-outline-success me-1" onClick={() => setSharing(q)}>Public / lớp</button>}
                  {q.classes.length > 0 && <button type="button" className="btn btn-sm btn-outline-secondary me-1" onClick={() => navigate(`/quizzes/${q.quiz_id}/results`)}>Kết quả</button>}
                  {q.manage === 'FULL' && <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => remove(q.quiz_id)}>Xoá</button>}
                </td>
              </tr>
            ))}
            {!quizzes.length && <tr><td colSpan={5} className="text-muted">Chưa có quiz nào.</td></tr>}
          </tbody>
        </table>
      )}

      {manual && (
        <Modal title="Tạo quiz (soạn tay)" onClose={() => setManual(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!manual.title.trim()} onClick={createManual}>Tạo và soạn câu hỏi</button>}>
          <input className="form-control mb-2" placeholder="Tên quiz" value={manual.title} onChange={(e) => setManual({...manual, title: e.target.value})} />
          <input className="form-control" placeholder="Phạm vi (vd: chương 1)" value={manual.scope} onChange={(e) => setManual({...manual, scope: e.target.value})} />
          <div className="form-text">Quiz tạo ra ở trạng thái nháp (public tắt), chỉ bạn thấy.</div>
        </Modal>
      )}

      {aiForm && (
        <Modal title="AI soạn bản nháp" onClose={() => setAiForm(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!aiForm.scope.trim()}
                               onClick={() => { setJob({course: course.course_id, title: aiForm.title, scope: aiForm.scope, num_questions: aiForm.num, class_ids: aiForm.classes}); setAiForm(null); }}>Tạo</button>}>
          <input className="form-control mb-2" placeholder="Tên quiz (không bắt buộc)" value={aiForm.title} onChange={(e) => setAiForm({...aiForm, title: e.target.value})} />
          <input className="form-control mb-2" placeholder="Phạm vi (vd: chương 1)" value={aiForm.scope} onChange={(e) => setAiForm({...aiForm, scope: e.target.value})} />
          <label className="form-label">Số câu (5–20)</label>
          <NumInput value={aiForm.num} onChange={(num) => setAiForm({...aiForm, num})} />
          <label className="form-label mt-2">Lớp sẽ dùng</label>
          <ClassPicker classes={myClasses} selected={aiForm.classes} onChange={(classes) => setAiForm({...aiForm, classes})} />
          <div className="form-text">AI chỉ lấy nguồn từ giáo trình + tài liệu public gắn với tất cả các lớp đã chọn. Không chọn lớp thì chỉ dùng giáo trình.</div>
        </Modal>
      )}

      {job && <GenerateModal body={job} onDone={onGenerated} onClose={() => { setJob(null); load(); }} />}
      {sharing && <QuizShareModal quiz={sharing} onClose={() => setSharing(null)} onSaved={() => { setSharing(null); load(); }} />}
    </div>
  );
}

function TeacherOrAdminQuizzes({isAdmin}) {
  const [params, setParams] = useSearchParams();
  const [courses, setCourses] = useState([]);
  const [error, setError] = useState(null);
  useEffect(() => {
    coursesApi.list(isAdmin ? {} : {mine: true}).then(setCourses).catch(setError);
  }, [isAdmin]);
  const course = courses.find((c) => String(c.course_id) === params.get('course'));
  if (course) return <CourseQuizzes course={course} isAdmin={isAdmin} onBack={() => setParams({})} />;
  return (
    <div>
      <h4>Quiz</h4>
      <ErrorAlert error={error} />
      <FolderGrid courses={courses} onOpen={(c) => setParams({course: c.course_id})} empty={isAdmin ? 'Chưa có môn nào.' : 'Bạn chưa có lớp nào.'} />
    </div>
  );
}

export default function Quizzes() {
  const {user} = useAuth();
  if (user.role === 'STUDENT') return <StudentQuizzes />;
  return <TeacherOrAdminQuizzes isAdmin={user.role === 'ADMIN'} />;
}
