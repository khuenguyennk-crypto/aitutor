import {useEffect, useRef, useState} from 'react';
import {useNavigate} from 'react-router-dom';
import {ArrowLeft, CalendarDays} from 'lucide-react';
import {downloadFile, request, requestBlob} from '../api/http.js';

export function ErrorAlert({error, onClose}) {
  if (!error) return null;
  return (
    <div className="alert alert-danger d-flex justify-content-between align-items-start">
      <span>{error.message || String(error)}</span>
      {onClose && <button type="button" className="btn-close" onClick={onClose} aria-label="Đóng" />}
    </div>
  );
}

export function Loading({text = 'Đang tải...'}) {
  return <div className="text-muted py-3">{text}</div>;
}

export function Modal({title, children, onClose, footer, size = ''}) {
  return (
    <div className="modal d-block" style={{background: 'rgba(0,0,0,.4)'}} role="dialog">
      <div className={`modal-dialog modal-dialog-scrollable ${size}`}>
        <div className="modal-content">
          <div className="modal-header">
            <h5 className="modal-title">{title}</h5>
            <button type="button" className="btn-close" onClick={onClose} aria-label="Đóng" />
          </div>
          <div className="modal-body">{children}</div>
          {footer && <div className="modal-footer">{footer}</div>}
        </div>
      </div>
    </div>
  );
}

export function FolderGrid({courses, onOpen, empty = 'Chưa có môn nào.'}) {
  if (!courses.length) return <div className="text-muted">{empty}</div>;
  return (
    <div className="row g-3">
      {courses.map((c) => (
        <div className="col-sm-6 col-lg-3" key={c.course_id}>
          <div className="card course-card h-100" onClick={() => onOpen(c)} role="button" tabIndex={0}
               onKeyDown={(e) => { if (e.key === 'Enter') onOpen(c); }}>
            <div className="card-body">
              <div className="fw-semibold">{c.name}</div>
              <div className="small text-muted">{c.code}</div>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export function ImportButtons({paths, onDone}) {
  const inputRef = useRef(null);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function upload(e) {
    const file = e.target.files[0];
    e.target.value = '';
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    setBusy(true);
    setError(null);
    try {
      setReport(await request(paths.upload, {method: 'POST', body: form}));
      if (onDone) onDone();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="btn btn-outline-secondary btn-sm" onClick={() => downloadFile(paths.template, paths.file).catch(setError)}>
        Tải file mẫu
      </button>
      <button type="button" className="btn btn-outline-primary btn-sm" disabled={busy} onClick={() => inputRef.current.click()}>
        {busy ? 'Đang import...' : 'Import Excel'}
      </button>
      <input ref={inputRef} type="file" accept=".xlsx" hidden onChange={upload} />
      {error && <ErrorAlert error={error} onClose={() => setError(null)} />}
      {report && (
        <Modal title="Kết quả import" onClose={() => setReport(null)}>
          <p>Tạo mới: <b>{report.created}</b> · Cập nhật: <b>{report.updated}</b> · Bỏ qua: <b>{report.skipped}</b> · Lỗi: <b>{report.errors.length}</b></p>
          {report.errors.length > 0 && (
            <ul className="small text-danger">
              {report.errors.map((e) => <li key={`${e.row}-${e.message}`}>Dòng {e.row}: {e.message}</li>)}
            </ul>
          )}
        </Modal>
      )}
    </>
  );
}

export function AuthImage({path, className}) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let objectUrl = null;
    requestBlob(path).then((blob) => {
      objectUrl = URL.createObjectURL(blob);
      setUrl(objectUrl);
    }).catch(() => setUrl(null));
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);
  if (!url) return null;
  return <img src={url} alt="Hình của câu hỏi" className={className} />;
}

export function ClassPicker({classes, selected, onChange, empty = 'Bạn không có lớp đang dạy nào trong môn này.'}) {
  if (!classes.length) return <div className="text-muted small">{empty}</div>;
  function toggle(id) {
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  }
  return (
    <div className="d-flex flex-wrap gap-3">
      {classes.map((c) => (
        <label key={c.class_id} className="form-check">
          <input type="checkbox" className="form-check-input" checked={selected.includes(c.class_id)} onChange={() => toggle(c.class_id)} />
          <span className="form-check-label">{c.code}</span>
        </label>
      ))}
    </div>
  );
}

export function useAutoRefresh(reload, seconds = 20) {
  useEffect(() => {
    const timer = setInterval(() => {
      if (!document.hidden) {
        reload();
      }
    }, seconds * 1000);
    return () => clearInterval(timer);
  }, [reload, seconds]);
}

export function notifyPendingChanged() {
  window.dispatchEvent(new Event('aitutor:pending-changed'));
}

export function BackButton({to, onClick, children}) {
  const navigate = useNavigate();
  function goBack() {
    if (onClick) {
      onClick();
    } else if (to) {
      navigate(to);
    } else {
      navigate(-1);
    }
  }
  return (
    <button type="button" className="btn btn-sm back-btn mb-3" onClick={goBack}>
      <ArrowLeft size={16} />
      {children}
    </button>
  );
}

function toDisplayDate(apiDate) {
  if (!apiDate) {
    return '';
  }
  const parts = apiDate.split('-');
  const year = parts[0];
  const month = parts[1];
  const day = parts[2];
  return `${day}/${month}/${year}`;
}

function toApiDate(text) {
  const match = text.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!match) {
    return null;
  }
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const check = new Date(year, month - 1, day);
  if (check.getFullYear() !== year || check.getMonth() !== month - 1 || check.getDate() !== day) {
    return null;
  }
  const monthText = String(month).padStart(2, '0');
  const dayText = String(day).padStart(2, '0');
  return `${year}-${monthText}-${dayText}`;
}

export function DateInput({value, onChange, id, className = ''}) {
  const [text, setText] = useState(toDisplayDate(value));
  const pickerRef = useRef(null);
  const lastSent = useRef(value);

  useEffect(() => {
    if (value === lastSent.current) {
      return;
    }
    lastSent.current = value;
    setText(toDisplayDate(value));
  }, [value]);

  function send(apiDate) {
    lastSent.current = apiDate;
    onChange(apiDate);
  }

  function handleText(newText) {
    setText(newText);
    const apiDate = toApiDate(newText);
    if (apiDate === null) {
      send('');
    } else {
      send(apiDate);
    }
  }

  function handlePicker(apiDate) {
    setText(toDisplayDate(apiDate));
    send(apiDate);
  }

  function openPicker() {
    const picker = pickerRef.current;
    if (!picker) {
      return;
    }
    if (picker.showPicker) {
      picker.showPicker();
    } else {
      picker.click();
    }
  }

  const invalid = text.trim() !== '' && toApiDate(text) === null;
  return (
    <div className={`input-group date-input${invalid ? ' has-validation' : ''} ${className}`}>
      <input id={id} type="text" inputMode="numeric" className={`form-control${invalid ? ' is-invalid' : ''}`}
             placeholder="ngày/tháng/năm" value={text} onChange={(e) => handleText(e.target.value)} />
      <button type="button" className="btn btn-outline-secondary" onClick={openPicker} aria-label="Chọn ngày trên lịch">
        <CalendarDays size={18} />
      </button>
      <input ref={pickerRef} type="date" className="date-input-picker" tabIndex={-1} aria-hidden="true"
             value={value || ''} onChange={(e) => handlePicker(e.target.value)} />
      {invalid && <div className="invalid-feedback">Nhập theo dạng ngày/tháng/năm, ví dụ 24/12/2026.</div>}
    </div>
  );
}

export function formatDate(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleDateString('vi-VN');
}

export function sourceLabel(s) {
  const label = s.page_label || 'trang';
  const pages = s.page_end && s.page_end !== s.page ? `${s.page}–${s.page_end}` : s.page;
  return `Tài liệu "${s.title}", ${label} ${pages}`;
}
