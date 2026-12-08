import {useCallback, useEffect, useState} from 'react';
import {useNavigate, useSearchParams} from 'react-router-dom';
import {useAuth} from '../AuthContext.jsx';
import {classesApi, coursesApi, importPaths, requestsApi, usersApi} from '../api/index.js';
import {BackButton, ErrorAlert, FolderGrid, ImportButtons, Loading, Modal, useAutoRefresh} from '../components/common.jsx';
import Requests from './Requests.jsx';

const DELETING_BADGE = <span className="badge text-bg-warning">Đang xoá…</span>;

function useReloadWhile(active, load) {
  useEffect(() => {
    if (!active) {
      return undefined;
    }
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [active, load]);
}

function userStatus(u) {
  if (u.status === 'DELETING') return DELETING_BADGE;
  if (u.is_active) return 'Hoạt động';
  return <span className="text-danger">Đã khoá</span>;
}

function ClassTable({course, isAdmin, onBack}) {
  const navigate = useNavigate();
  const [classes, setClasses] = useState(null);
  const [teachers, setTeachers] = useState([]);
  const [form, setForm] = useState(null);
  const [transfer, setTransfer] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    classesApi.list(course.course_id).then(setClasses).catch(setError);
  }, [course.course_id]);
  useEffect(load, [load]);
  useEffect(() => {
    if (isAdmin) usersApi.list('TEACHER').then(setTeachers).catch(setError);
  }, [isAdmin]);

  async function act(fn, question) {
    if (question && !window.confirm(question)) return;
    try {
      await fn();
      setForm(null);
      setTransfer(null);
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
        {isAdmin && <ImportButtons paths={importPaths.classes(course.course_id)} onDone={load} />}
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!classes ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>Mã lớp</th><th>Học kỳ</th>{isAdmin && <th>GV</th>}<th>Sĩ số</th><th>Trạng thái</th><th /></tr></thead>
          <tbody>
            {classes.map((c) => (
              <tr key={c.class_id}>
                <td><button type="button" className="btn btn-link p-0" onClick={() => navigate(`/manage/classes/${c.class_id}`)}>{c.code}</button></td>
                <td>{c.semester}</td>
                {isAdmin && <td>{c.teacher_name}</td>}
                <td>{c.student_count}</td>
                <td>{c.status === 'ACTIVE' ? 'Đang hoạt động' : 'Đã kết thúc'}</td>
                <td className="text-end text-nowrap">
                  <button type="button" className="btn btn-sm btn-outline-primary me-1" onClick={() => navigate(`/manage/classes/${c.class_id}`)}>DS sinh viên</button>
                  {isAdmin && c.status === 'ACTIVE' && (
                    <>
                      <button type="button" className="btn btn-sm btn-outline-secondary me-1" onClick={() => setTransfer({cls: c, teacher: ''})}>Chuyển GV</button>
                      <button type="button" className="btn btn-sm btn-outline-warning" onClick={() => act(() => classesApi.end(c.class_id), `Kết thúc lớp ${c.code}?`)}>Kết thúc lớp</button>
                    </>
                  )}
                  {isAdmin && c.status === 'ENDED' && (
                    <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => act(() => classesApi.remove(c.class_id), `Xoá hẳn lớp ${c.code}? Kết quả quiz của lớp sẽ bị xoá.`)}>Xoá</button>
                  )}
                </td>
              </tr>
            ))}
            {!classes.length && <tr><td colSpan={6} className="text-muted">Chưa có lớp nào.</td></tr>}
          </tbody>
        </table>
      )}
      {isAdmin && <button type="button" className="btn btn-primary" onClick={() => setForm({code: '', name: '', semester: '', teacher: ''})}>Mở lớp</button>}

      {form && (
        <Modal title="Mở lớp" onClose={() => setForm(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!form.code || !form.teacher}
                               onClick={() => act(() => classesApi.create({...form, course: course.course_id, teacher: Number(form.teacher)}))}>Lưu</button>}>
          <input className="form-control mb-2" placeholder="Mã lớp (vd LSD-01)" value={form.code} onChange={(e) => setForm({...form, code: e.target.value})} />
          <input className="form-control mb-2" placeholder="Tên lớp" value={form.name} onChange={(e) => setForm({...form, name: e.target.value})} />
          <input className="form-control mb-2" placeholder="Học kỳ (vd HK1 2026-2027)" value={form.semester} onChange={(e) => setForm({...form, semester: e.target.value})} />
          <select className="form-select" value={form.teacher} onChange={(e) => setForm({...form, teacher: e.target.value})}>
            <option value="">-- Chọn GV --</option>
            {teachers.map((t) => <option key={t.user_id} value={t.user_id}>{t.full_name} ({t.email})</option>)}
          </select>
        </Modal>
      )}
      {transfer && (
        <Modal title={`Chuyển lớp ${transfer.cls.code} cho GV khác`} onClose={() => setTransfer(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!transfer.teacher}
                               onClick={() => act(() => classesApi.transfer(transfer.cls.class_id, Number(transfer.teacher)))}>Chuyển</button>}>
          <select className="form-select" value={transfer.teacher} onChange={(e) => setTransfer({...transfer, teacher: e.target.value})}>
            <option value="">-- Chọn GV mới --</option>
            {teachers.filter((t) => t.user_id !== transfer.cls.teacher_id).map((t) => <option key={t.user_id} value={t.user_id}>{t.full_name} ({t.email})</option>)}
          </select>
          <div className="form-text">Tài liệu lớp, quiz, kết quả vẫn ở lại lớp; GV mới thấy ngay, GV cũ hết quyền với lớp.</div>
        </Modal>
      )}
    </div>
  );
}

function ClassesByCourse({isAdmin}) {
  const [params, setParams] = useSearchParams();
  const [courses, setCourses] = useState([]);
  const [error, setError] = useState(null);
  useEffect(() => {
    coursesApi.list(isAdmin ? {} : {mine: true})
      .then((rows) => setCourses(rows.filter((c) => c.status !== 'DELETING')))
      .catch(setError);
  }, [isAdmin]);
  const course = courses.find((c) => String(c.course_id) === params.get('course'));
  if (course) return <ClassTable course={course} isAdmin={isAdmin} onBack={() => setParams(isAdmin ? {tab: 'classes'} : {})} />;
  return (
    <>
      <ErrorAlert error={error} />
      <FolderGrid courses={courses} onOpen={(c) => setParams(isAdmin ? {tab: 'classes', course: c.course_id} : {course: c.course_id})}
                  empty={isAdmin ? 'Chưa có môn nào.' : 'Bạn chưa có lớp nào.'} />
    </>
  );
}

function CourseTab() {
  const [courses, setCourses] = useState(null);
  const [form, setForm] = useState(null);
  const [error, setError] = useState(null);
  const load = useCallback(() => coursesApi.list().then(setCourses).catch(setError), []);
  useEffect(() => {
    load();
  }, [load]);
  const hasDeleting = courses !== null && courses.some((course) => course.status === 'DELETING');
  useReloadWhile(hasDeleting, load);

  async function save() {
    try {
      if (form.course_id) await coursesApi.update(form.course_id, form);
      else await coursesApi.create(form);
      setForm(null);
      load();
    } catch (err) {
      setError(err);
    }
  }

  async function remove(c) {
    if (!window.confirm(`Xoá môn ${c.name}? Mọi lớp, tài liệu, quiz, lịch thi của môn sẽ bị xoá.`)) return;
    try {
      await coursesApi.remove(c.course_id);
      load();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <div className="d-flex gap-2 justify-content-end mb-2"><ImportButtons paths={importPaths.courses} onDone={load} /></div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!courses ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>ID</th><th>Mã môn</th><th>Tên môn</th><th>Số lớp</th><th>Số SV</th><th /></tr></thead>
          <tbody>
            {courses.map((c) => (
              <tr key={c.course_id}>
                <td>{c.course_id}</td><td>{c.code}</td><td>{c.name}</td><td>{c.class_count}</td><td>{c.student_count}</td>
                <td className="text-end">
                  {c.status === 'DELETING' ? DELETING_BADGE : (
                    <>
                      <button type="button" className="btn btn-sm btn-outline-primary me-1" onClick={() => setForm({...c})}>Sửa</button>
                      <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => remove(c)}>Xoá</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <button type="button" className="btn btn-primary" onClick={() => setForm({code: '', name: '', description: ''})}>Thêm môn</button>
      {form && (
        <Modal title={form.course_id ? 'Sửa môn' : 'Thêm môn'} onClose={() => setForm(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!form.code || !form.name} onClick={save}>Lưu</button>}>
          <input className="form-control mb-2" placeholder="Mã môn" value={form.code} onChange={(e) => setForm({...form, code: e.target.value})} />
          <input className="form-control mb-2" placeholder="Tên môn" value={form.name} onChange={(e) => setForm({...form, name: e.target.value})} />
          <textarea className="form-control" placeholder="Mô tả" value={form.description || ''} onChange={(e) => setForm({...form, description: e.target.value})} />
        </Modal>
      )}
    </div>
  );
}

function UserTab({role}) {
  const {user} = useAuth();
  const [users, setUsers] = useState(null);
  const [search, setSearch] = useState('');
  const [form, setForm] = useState(null);
  const [error, setError] = useState(null);
  const isStudent = role === 'STUDENT';

  const load = useCallback(() => usersApi.list(role, search).then(setUsers).catch(setError), [role, search]);
  useEffect(() => {
    load();
  }, [load]);
  const hasDeleting = users !== null && users.some((row) => row.status === 'DELETING');
  useReloadWhile(hasDeleting, load);

  async function run(fn, question) {
    if (question && !window.confirm(question)) return;
    try {
      await fn();
      setForm(null);
      load();
    } catch (err) {
      setError(err);
    }
  }

  function save() {
    const body = {email: form.email, full_name: form.full_name, student_code: form.student_code, phone: form.phone};
    if (form.user_id) return run(() => usersApi.update(form.user_id, body));
    return run(() => usersApi.create({...body, role}));
  }

  const paths = role === 'TEACHER' ? importPaths.teachers : role === 'STUDENT' ? importPaths.students : null;
  return (
    <div>
      <div className="d-flex gap-2 mb-2">
        <input className="form-control w-auto" placeholder={isStudent ? 'Tìm theo tên, email, MSSV' : 'Tìm theo tên, email'} value={search} onChange={(e) => setSearch(e.target.value)} />
        <div className="ms-auto d-flex gap-2">{paths && <ImportButtons paths={paths} onDone={load} />}</div>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!users ? <Loading /> : (
        <table className="table bg-white align-middle">
          <thead><tr><th>ID</th>{isStudent && <th>MSSV</th>}<th>Họ tên</th>{!isStudent && <th>SĐT</th>}<th>Email</th><th>Trạng thái</th><th /></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.user_id}>
                <td>{u.user_id}</td>{isStudent && <td>{u.student_code}</td>}<td>{u.full_name}</td>{!isStudent && <td>{u.phone}</td>}<td>{u.email}</td>
                <td>{userStatus(u)}</td>
                <td className="text-end text-nowrap">
                  {u.status !== 'DELETING' && <button type="button" className="btn btn-sm btn-outline-primary me-1" onClick={() => setForm({...u})}>Sửa</button>}
                  {u.status !== 'DELETING' && u.user_id !== user.user_id && (
                    <>
                      <button type="button" className="btn btn-sm btn-outline-secondary me-1" onClick={() => run(() => usersApi.update(u.user_id, {is_active: !u.is_active}))}>
                        {u.is_active ? 'Khoá' : 'Mở khoá'}
                      </button>
                      <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => run(() => usersApi.remove(u.user_id), `Xoá tài khoản ${u.full_name}?`)}>Xoá</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <button type="button" className="btn btn-primary" onClick={() => setForm({email: '', full_name: '', student_code: '', phone: ''})}>Thêm</button>
      {form && (
        <Modal title={form.user_id ? 'Sửa thông tin' : 'Thêm người dùng'} onClose={() => setForm(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!form.email || !form.full_name || (isStudent && !form.student_code)} onClick={save}>Lưu</button>}>
          <input className="form-control mb-2" placeholder="Họ tên" value={form.full_name || ''} onChange={(e) => setForm({...form, full_name: e.target.value})} />
          {isStudent
            ? <input className="form-control mb-2" placeholder="MSSV" value={form.student_code || ''} onChange={(e) => setForm({...form, student_code: e.target.value})} />
            : <input className="form-control mb-2" placeholder="SĐT" value={form.phone || ''} onChange={(e) => setForm({...form, phone: e.target.value})} />}
          <input className="form-control" placeholder="Email Google" value={form.email || ''} onChange={(e) => setForm({...form, email: e.target.value})} />
        </Modal>
      )}
    </div>
  );
}

const TABS = [
  ['courses', 'Môn'], ['teachers', 'GV'], ['students', 'SV'], ['admins', 'Admin'], ['classes', 'Lớp'], ['requests', 'Yêu cầu chờ duyệt'],
];

function AdminManage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'courses';
  const [pending, setPending] = useState(0);

  const loadPending = useCallback(() => {
    requestsApi.count().then((data) => setPending(data.count)).catch(() => {});
  }, []);
  useEffect(() => {
    loadPending();
  }, [loadPending, tab]);
  useAutoRefresh(loadPending);
  useEffect(() => {
    window.addEventListener('aitutor:pending-changed', loadPending);
    return () => window.removeEventListener('aitutor:pending-changed', loadPending);
  }, [loadPending]);
  return (
    <div>
      <h4>Quản lý</h4>
      <ul className="nav nav-tabs mb-3">
        {TABS.map(([key, label]) => (
          <li className="nav-item" key={key}>
            <button type="button" className={`nav-link ${tab === key ? 'active' : ''}`} onClick={() => setParams({tab: key})}>
              {label}
              {key === 'requests' && pending > 0 && <span className="badge bg-danger ms-2">{pending}</span>}
            </button>
          </li>
        ))}
      </ul>
      {tab === 'courses' && <CourseTab />}
      {tab === 'teachers' && <UserTab key="t" role="TEACHER" />}
      {tab === 'students' && <UserTab key="s" role="STUDENT" />}
      {tab === 'admins' && <UserTab key="a" role="ADMIN" />}
      {tab === 'classes' && <ClassesByCourse isAdmin />}
      {tab === 'requests' && <Requests />}
    </div>
  );
}

export default function Manage() {
  const {user} = useAuth();
  if (user.role === 'ADMIN') return <AdminManage />;
  return (
    <div>
      <h4>Quản lý</h4>
      <ClassesByCourse isAdmin={false} />
    </div>
  );
}
