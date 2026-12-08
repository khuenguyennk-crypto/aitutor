import {useCallback, useEffect, useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {useAuth} from '../AuthContext.jsx';
import {classesApi, coursesApi, documentsApi} from '../api/index.js';
import {downloadFile, openFile} from '../api/http.js';
import {BackButton, ClassPicker, ErrorAlert, FolderGrid, Loading, Modal, formatDate} from '../components/common.jsx';

const STATUS = {PROCESSING: 'Đang xử lý', COMPLETED: 'Đã xử lý', FAILED: 'Lỗi'};

function StatusBadge({doc}) {
  const color = {PROCESSING: 'warning', COMPLETED: 'success', FAILED: 'danger'}[doc.status];
  return (
    <span className={`badge bg-${color}`} title={doc.error_message || ''}>
      {STATUS[doc.status]}{doc.status === 'PROCESSING' ? ` ${doc.progress}%` : ''}
    </span>
  );
}

function DocTable({docs, courses, showCourse, onChanged, onShare, setError}) {
  const courseName = (id) => (courses.find((c) => c.course_id === id) || {}).name || '';

  async function act(fn) {
    try {
      await fn();
      onChanged();
    } catch (err) {
      setError(err);
    }
  }

  if (!docs.length) return <div className="text-muted">Chưa có tài liệu.</div>;
  return (
    <table className="table table-hover bg-white align-middle">
      <thead>
        <tr>
          <th>Tên file</th>
          {showCourse && <th>Môn</th>}
          <th>Loại</th><th>Lớp được xem</th><th>Ngày đăng</th><th>Trạng thái</th><th />
        </tr>
      </thead>
      <tbody>
        {docs.map((d) => (
          <tr key={d.document_id}>
            <td>
              {d.title}
              {d.uploaded_by_name && <div className="small text-muted">Người đăng: {d.uploaded_by_name}</div>}
            </td>
            {showCourse && <td>{courseName(d.course_id)}</td>}
            <td>{d.scope === 'CORE' ? 'Giáo trình' : 'Tài liệu lớp'}</td>
            <td>
              {d.scope === 'CLASS' && (
                <>
                  <span className={`badge me-1 ${d.is_public ? 'bg-success' : 'bg-secondary'}`}>{d.is_public ? 'Public' : 'Tắt public'}</span>
                  {d.classes.map((c) => c.code).join(', ')}
                </>
              )}
            </td>
            <td>{formatDate(d.uploaded_at)}</td>
            <td><StatusBadge doc={d} /></td>
            <td className="text-end text-nowrap">
              <button type="button" className="btn btn-sm btn-outline-primary me-1" disabled={d.status !== 'COMPLETED' && d.file_type !== 'pdf'}
                      onClick={() => openFile(documentsApi.viewPath(d.document_id)).catch(setError)}>Xem</button>
              {d.can_download && (
                <button type="button" className="btn btn-sm btn-outline-secondary me-1"
                        onClick={() => downloadFile(documentsApi.downloadPath(d.document_id), d.original_name || d.title).catch(setError)}>Tải</button>
              )}
              {onShare && d.scope === 'CLASS' && d.manage !== 'NONE' && (
                <button type="button" className="btn btn-sm btn-outline-success me-1" onClick={() => onShare(d)}>Public / lớp</button>
              )}
              {d.manage === 'FULL' && (
                <>
                  <button type="button" className="btn btn-sm btn-outline-warning me-1" onClick={() => act(() => documentsApi.process(d.document_id))}>Đọc lại</button>
                  <button type="button" className="btn btn-sm btn-outline-danger"
                          onClick={() => window.confirm('Xoá tài liệu này?') && act(() => documentsApi.remove(d.document_id))}>Xoá</button>
                </>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function UploadForm({courseId, scope, onDone, setError}) {
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) {
      setError(new Error('File lớn hơn 20 MB'));
      return;
    }
    const form = new FormData();
    form.append('course', courseId);
    form.append('scope', scope);
    form.append('title', title);
    form.append('file', file);
    setBusy(true);
    try {
      await documentsApi.upload(form);
      setFile(null);
      setTitle('');
      e.target.reset();
      onDone();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="d-flex gap-2 align-items-center mb-3" onSubmit={submit}>
      <input type="file" className="form-control w-auto" accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files[0])} />
      <input className="form-control w-auto" placeholder="Tên hiển thị (không bắt buộc)" value={title} onChange={(e) => setTitle(e.target.value)} />
      <button type="submit" className="btn btn-primary" disabled={!file || busy}>{busy ? 'Đang upload...' : 'Upload'}</button>
      <span className="small text-muted">{scope === 'CLASS' ? 'Upload xong ở trạng thái public tắt: chỉ bạn thấy.' : 'PDF, DOCX, TXT, tối đa 20 MB.'}</span>
    </form>
  );
}

function ShareModal({doc, onClose, onSaved}) {
  const [myClasses, setMyClasses] = useState([]);
  const [isPublic, setIsPublic] = useState(doc.is_public);
  const [selected, setSelected] = useState(doc.classes.map((c) => c.class_id));
  const [error, setError] = useState(null);

  useEffect(() => {
    classesApi.list(doc.course_id).then((list) => setMyClasses(list)).catch(setError);
  }, [doc.course_id]);

  const mine = new Set(myClasses.map((c) => c.class_id));
  const pickable = myClasses.filter((c) => c.status === 'ACTIVE' || selected.includes(c.class_id));
  const others = doc.classes.filter((c) => !mine.has(c.class_id));
  const partial = doc.manage === 'PARTIAL';

  async function save() {
    try {
      await documentsApi.sharing(doc.document_id, isPublic, selected);
      onSaved();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <Modal title={`Public / lớp: ${doc.title}`} onClose={onClose}
           footer={<button type="button" className="btn btn-primary" onClick={save}>Lưu</button>}>
      <ErrorAlert error={error} />
      {partial && <div className="alert alert-info small">Tài liệu còn gắn lớp của GV khác: bạn chỉ gỡ được lớp mình.</div>}
      <div className="form-check form-switch mb-3">
        <input className="form-check-input" type="checkbox" id="pub" checked={isPublic} disabled={partial} onChange={(e) => setIsPublic(e.target.checked)} />
        <label className="form-check-label" htmlFor="pub">Public (SV các lớp được chọn xem, tải được; chatbot dùng làm nguồn)</label>
      </div>
      <div className="mb-2 fw-semibold">Lớp của bạn</div>
      <ClassPicker classes={pickable} selected={selected} onChange={setSelected} />
      {others.length > 0 && <div className="small text-muted mt-2">Lớp của GV khác (giữ nguyên): {others.map((c) => c.code).join(', ')}</div>}
    </Modal>
  );
}

function CourseDocs({course, scope, uploadScope, canShare, onBack}) {
  const [docs, setDocs] = useState(null);
  const [sharing, setSharing] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    documentsApi.list({course: course.course_id, scope}).then(setDocs).catch(setError);
  }, [course.course_id, scope]);

  useEffect(load, [load]);
  useEffect(() => {
    if (!docs || !docs.some((d) => d.status === 'PROCESSING')) return undefined;
    const t = setTimeout(load, 3000);
    return () => clearTimeout(t);
  }, [docs, load]);

  return (
    <div>
      <BackButton onClick={onBack}>Danh sách môn</BackButton>
      <h5>{course.code} – {course.name}</h5>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {uploadScope && <UploadForm courseId={course.course_id} scope={uploadScope} onDone={load} setError={setError} />}
      {!docs ? <Loading /> : <DocTable docs={docs} courses={[course]} onChanged={load} onShare={canShare ? setSharing : null} setError={setError} />}
      {sharing && <ShareModal doc={sharing} onClose={() => setSharing(null)} onSaved={() => { setSharing(null); load(); }} />}
    </div>
  );
}

function StudentDocs() {
  const [courses, setCourses] = useState([]);
  const [docs, setDocs] = useState(null);
  const [allCourses, setAllCourses] = useState(false);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState(null);

  useEffect(() => {
    coursesApi.list().then(setCourses).catch(setError);
  }, []);
  useEffect(() => {
    documentsApi.list({all_courses: allCourses, course: filter}).then(setDocs).catch(setError);
  }, [allCourses, filter]);

  const options = allCourses ? courses : courses.filter((c) => c.is_mine);
  return (
    <div>
      <div className="d-flex gap-3 align-items-center mb-3">
        <h4 className="mb-0 me-auto">Tài liệu</h4>
        <div className="form-check form-switch">
          <input className="form-check-input" type="checkbox" id="all" checked={allCourses} onChange={(e) => { setAllCourses(e.target.checked); setFilter(''); }} />
          <label className="form-check-label" htmlFor="all">Tất cả môn</label>
        </div>
        <select className="form-select w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Tất cả</option>
          {options.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
        </select>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!docs ? <Loading /> : <DocTable docs={docs} courses={courses} showCourse onChanged={() => {}} setError={setError} />}
    </div>
  );
}

function TeacherDocs() {
  const [params, setParams] = useSearchParams();
  const [courses, setCourses] = useState([]);
  const [error, setError] = useState(null);
  useEffect(() => {
    coursesApi.list({mine: true}).then(setCourses).catch(setError);
  }, []);
  const course = courses.find((c) => String(c.course_id) === params.get('course'));
  if (course) {
    return <CourseDocs course={course} uploadScope="CLASS" canShare onBack={() => setParams({})} />;
  }
  return (
    <div>
      <h4>Tài liệu</h4>
      <ErrorAlert error={error} />
      <FolderGrid courses={courses} onOpen={(c) => setParams({course: c.course_id})} empty="Bạn chưa có lớp nào." />
    </div>
  );
}

function AdminDocs() {
  const [params, setParams] = useSearchParams();
  const [courses, setCourses] = useState([]);
  const [error, setError] = useState(null);
  const tab = params.get('tab') || 'CORE';
  useEffect(() => {
    coursesApi.list().then(setCourses).catch(setError);
  }, []);
  const course = courses.find((c) => String(c.course_id) === params.get('course'));
  return (
    <div>
      <h4>Tài liệu</h4>
      <ul className="nav nav-tabs mb-3">
        <li className="nav-item"><button type="button" className={`nav-link ${tab === 'CORE' ? 'active' : ''}`} onClick={() => setParams({tab: 'CORE'})}>Giáo trình</button></li>
        <li className="nav-item"><button type="button" className={`nav-link ${tab === 'CLASS' ? 'active' : ''}`} onClick={() => setParams({tab: 'CLASS'})}>Tài liệu lớp</button></li>
      </ul>
      <ErrorAlert error={error} />
      {course ? (
        <CourseDocs key={`${tab}-${course.course_id}`} course={course} scope={tab} uploadScope={tab === 'CORE' ? 'CORE' : null}
                    onBack={() => setParams({tab})} />
      ) : (
        <FolderGrid courses={courses} onOpen={(c) => setParams({tab, course: c.course_id})} />
      )}
    </div>
  );
}

export default function Documents() {
  const {user} = useAuth();
  if (user.role === 'STUDENT') return <StudentDocs />;
  if (user.role === 'TEACHER') return <TeacherDocs />;
  return <AdminDocs />;
}
