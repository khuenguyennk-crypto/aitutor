import {useEffect, useState} from 'react';
import {useNavigate} from 'react-router-dom';
import {Trash2} from 'lucide-react';
import {chatApi} from '../api/index.js';
import {ErrorAlert, Loading, formatDate} from '../components/common.jsx';

export default function ChatHistory() {
  const navigate = useNavigate();
  const [items, setItems] = useState(null);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState(null);

  function load() {
    chatApi.conversations().then(setItems).catch(setError);
  }
  useEffect(load, []);

  async function remove(id) {
    if (!window.confirm('Xoá hội thoại này?')) return;
    try {
      await chatApi.remove(id);
      load();
    } catch (err) {
      setError(err);
    }
  }

  if (!items) return <Loading />;
  const courses = [...new Map(items.map((c) => [c.course_id, c])).values()];
  const shown = filter ? items.filter((c) => c.course_id === Number(filter)) : items;

  return (
    <div>
      <div className="d-flex justify-content-between mb-3">
        <h4>Lịch sử chat</h4>
        <select className="form-select w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Tất cả môn</option>
          {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.course_code} – {c.course_name}</option>)}
        </select>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!shown.length && <div className="text-muted">Chưa có hội thoại nào.</div>}
      <div className="list-group">
        {shown.map((c) => (
          <div key={c.conversation_id} className="list-group-item list-group-item-action d-flex align-items-center gap-2">
            <button type="button" className="btn btn-link text-start text-decoration-none flex-grow-1 p-0" onClick={() => navigate(`/chat/${c.conversation_id}`)}>
              {c.title}
            </button>
            <span className="badge bg-secondary">[{c.course_code}]</span>
            <small className="text-muted">{formatDate(c.updated_at)}</small>
            <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => remove(c.conversation_id)} aria-label="Xoá"><Trash2 size={16} /></button>
          </div>
        ))}
      </div>
    </div>
  );
}
