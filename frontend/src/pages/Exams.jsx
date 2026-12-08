import {useCallback, useEffect, useState} from 'react';
import {useNavigate} from 'react-router-dom';
import {useAuth} from '../AuthContext.jsx';
import {examsApi} from '../api/index.js';
import {ErrorAlert, Loading, Modal} from '../components/common.jsx';

const WEEKDAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];

function toKey(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function mondayOf(dateStr) {
  const d = new Date(`${dateStr}T00:00:00`);
  const shift = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - shift);
  return d;
}

function DayCell({date, items, muted}) {
  return (
    <div className={`cal-cell${muted ? ' muted' : ''}`}>
      <div className="small text-muted">{date.getDate()}/{date.getMonth() + 1}</div>
      {items.map((it) => (
        <div className="cal-item" key={`${it.session_id}-${it.class_id}`} title={it.course_name}>
          {it.course_code} – {it.class_code}
        </div>
      ))}
    </div>
  );
}

function WeekView({days}) {
  const byDate = Object.fromEntries(days.map((d) => [d.date, d.items]));
  const weeks = [...new Set(days.map((d) => toKey(mondayOf(d.date))))].sort();
  const [index, setIndex] = useState(0);
  if (!weeks.length) return <div className="text-muted">Kỳ thi này chưa có đợt thi nào.</div>;
  const start = new Date(`${weeks[Math.min(index, weeks.length - 1)]}T00:00:00`);
  const cells = Array.from({length: 7}, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return d;
  });
  return (
    <div>
      <div className="d-flex align-items-center gap-2 mb-2">
        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={index === 0} onClick={() => setIndex(index - 1)}>‹</button>
        <span>Tuần {cells[0].toLocaleDateString('vi-VN')} – {cells[6].toLocaleDateString('vi-VN')}</span>
        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={index >= weeks.length - 1} onClick={() => setIndex(index + 1)}>›</button>
      </div>
      <div className="cal-grid mb-1">{WEEKDAYS.map((w) => <div key={w} className="text-center fw-semibold">{w}</div>)}</div>
      <div className="cal-grid">{cells.map((d) => <DayCell key={toKey(d)} date={d} items={byDate[toKey(d)] || []} />)}</div>
    </div>
  );
}

function MonthView({days}) {
  const byDate = Object.fromEntries(days.map((d) => [d.date, d.items]));
  const months = [...new Set(days.map((d) => d.date.slice(0, 7)))].sort();
  const [index, setIndex] = useState(0);
  if (!months.length) return <div className="text-muted">Kỳ thi này chưa có đợt thi nào.</div>;
  const [y, m] = months[Math.min(index, months.length - 1)].split('-').map(Number);
  const first = new Date(y, m - 1, 1);
  const start = mondayOf(toKey(first));
  const cells = Array.from({length: 42}, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return d;
  });
  return (
    <div>
      <div className="d-flex align-items-center gap-2 mb-2">
        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={index === 0} onClick={() => setIndex(index - 1)}>‹</button>
        <span>Tháng {m}/{y}</span>
        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={index >= months.length - 1} onClick={() => setIndex(index + 1)}>›</button>
      </div>
      <div className="cal-grid mb-1">{WEEKDAYS.map((w) => <div key={w} className="text-center fw-semibold">{w}</div>)}</div>
      <div className="cal-grid">
        {cells.map((d) => {
          const outside = d.getMonth() !== m - 1;
          return <DayCell key={toKey(d)} date={d} items={outside ? [] : byDate[toKey(d)] || []} muted={outside} />;
        })}
      </div>
    </div>
  );
}

export default function Exams() {
  const {user} = useAuth();
  const navigate = useNavigate();
  const isAdmin = user.role === 'ADMIN';
  const [periods, setPeriods] = useState(null);
  const [periodId, setPeriodId] = useState('');
  const [days, setDays] = useState(null);
  const [view, setView] = useState('week');
  const [form, setForm] = useState(null);
  const [error, setError] = useState(null);

  const loadPeriods = useCallback(() => {
    examsApi.periods().then((list) => {
      setPeriods(list);
      if (list.length) setPeriodId((cur) => (list.some((p) => String(p.period_id) === cur) ? cur : String(list[0].period_id)));
      else setPeriodId('');
    }).catch(setError);
  }, []);
  useEffect(loadPeriods, [loadPeriods]);

  useEffect(() => {
    if (!periodId) {
      setDays([]);
      return;
    }
    setDays(null);
    examsApi.calendar(periodId).then(setDays).catch(setError);
  }, [periodId]);

  async function createPeriod(confirm = false) {
    try {
      const p = await examsApi.createPeriod({...form, confirm});
      setForm(null);
      setPeriodId(String(p.period_id));
      loadPeriods();
    } catch (err) {
      if (err.code === 'PERIOD_LIMIT' && window.confirm(err.message)) createPeriod(true);
      else setError(err);
    }
  }

  async function removePeriod() {
    if (!window.confirm('Xoá kỳ thi này cùng mọi đợt thi của kỳ?')) return;
    try {
      await examsApi.removePeriod(periodId);
      setPeriodId('');
      loadPeriods();
    } catch (err) {
      setError(err);
    }
  }

  if (!periods) return <Loading />;
  return (
    <div>
      <h4 className="mb-3">Lịch thi</h4>
      <div className="toolbar-panel mb-3">
        <div className="d-flex align-items-center gap-2 flex-wrap mb-2">
          <label className="form-label" htmlFor="exam-period">Chọn kỳ thi cần xem lịch thi</label>
          <select id="exam-period" className="form-select w-auto" value={periodId} disabled={!periods.length}
                  onChange={(e) => setPeriodId(e.target.value)}>
            {!periods.length && <option value="">Chưa có kỳ thi nào</option>}
            {periods.map((p) => <option key={p.period_id} value={p.period_id}>{p.name}</option>)}
          </select>
          {isAdmin && (
            <button type="button" className="btn btn-outline-primary ms-auto" onClick={() => setForm({exam_type: 'FINAL', semester: ''})}>
              + Thêm kỳ thi
            </button>
          )}
        </div>
        <div className="d-flex gap-4 flex-wrap">
          <div className="form-check">
            <input className="form-check-input" type="radio" name="exam-view" id="view-week" checked={view === 'week'} onChange={() => setView('week')} />
            <label className="form-check-label" htmlFor="view-week">Xem lịch thi theo tuần</label>
          </div>
          <div className="form-check">
            <input className="form-check-input" type="radio" name="exam-view" id="view-month" checked={view === 'month'} onChange={() => setView('month')} />
            <label className="form-check-label" htmlFor="view-month">Xem lịch thi theo tháng</label>
          </div>
        </div>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {periodId && (!days ? <Loading /> : (view === 'month'
        ? <MonthView key={`m${periodId}`} days={days} />
        : <WeekView key={`w${periodId}`} days={days} />))}
      {isAdmin && periodId && (
        <div className="mt-3 d-flex gap-2">
          <button type="button" className="btn btn-primary" onClick={() => navigate(`/exams/${periodId}/sessions`)}>Chỉnh sửa lịch thi</button>
          <button type="button" className="btn btn-soft-danger" onClick={removePeriod}>Xoá kỳ thi</button>
        </div>
      )}
      {form && (
        <Modal title="Thêm kỳ thi" onClose={() => setForm(null)}
               footer={<button type="button" className="btn btn-primary" disabled={!form.semester.trim()} onClick={() => createPeriod(false)}>Lưu</button>}>
          <select className="form-select mb-2" value={form.exam_type} onChange={(e) => setForm({...form, exam_type: e.target.value})}>
            <option value="MIDTERM">Giữa kỳ</option>
            <option value="FINAL">Cuối kỳ</option>
          </select>
          <input className="form-control" placeholder="Học kỳ (vd HK1 2026-2027)" value={form.semester} onChange={(e) => setForm({...form, semester: e.target.value})} />
        </Modal>
      )}
    </div>
  );
}
