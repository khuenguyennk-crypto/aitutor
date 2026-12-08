import {useCallback, useEffect, useState} from 'react';
import {useParams} from 'react-router-dom';
import {quizzesApi} from '../api/index.js';
import {BackButton, ErrorAlert, Loading, formatDate, useAutoRefresh} from '../components/common.jsx';

export default function QuizResults() {
  const {quizId} = useParams();
  const [quiz, setQuiz] = useState(null);
  const [classId, setClassId] = useState('');
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    quizzesApi.get(quizId).then((q) => {
      setQuiz(q);
      if (q.classes.length) setClassId(String(q.classes[0].class_id));
    }).catch(setError);
  }, [quizId]);

  useEffect(() => {
    if (!classId) return;
    setData(null);
    quizzesApi.results(quizId, classId).then(setData).catch(setError);
  }, [quizId, classId]);

  const refresh = useCallback(() => {
    if (!classId) {
      return;
    }
    quizzesApi.results(quizId, classId).then(setData).catch(() => {});
  }, [quizId, classId]);
  useAutoRefresh(refresh);

  if (!quiz) return error ? <ErrorAlert error={error} /> : <Loading />;
  return (
    <div>
      <BackButton to={`/quizzes?course=${quiz.course_id}`}>Danh sách quiz</BackButton>
      <div className="d-flex align-items-center gap-3 mb-3">
        <h4 className="mb-0">Kết quả: {quiz.title}</h4>
        <select className="form-select w-auto" value={classId} onChange={(e) => setClassId(e.target.value)}>
          {quiz.classes.map((c) => <option key={c.class_id} value={c.class_id}>Lớp {c.code}</option>)}
        </select>
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {!data ? <Loading /> : (
        <>
          <div className="row g-3 mb-3">
            <div className="col"><div className="card card-body">Đã nộp: <b>{data.summary.submitted}</b></div></div>
            <div className="col"><div className="card card-body">Chưa làm: <b>{data.summary.not_started}</b></div></div>
            <div className="col"><div className="card card-body">Điểm TB (cao nhất): <b>{data.summary.average_best ?? '—'}</b> / {data.summary.question_count}</div></div>
          </div>
          <h5>Từng sinh viên</h5>
          <table className="table table-sm bg-white">
            <thead><tr><th>MSSV</th><th>Họ tên</th><th>Trạng thái</th><th>Số lần nộp</th><th>Điểm từng lần</th><th>Cao nhất</th><th>Nộp lần cuối</th></tr></thead>
            <tbody>
              {data.students.map((s) => (
                <tr key={s.student_id}>
                  <td>{s.student_code}</td><td>{s.full_name}</td><td>{s.status}</td><td>{s.submit_count}</td>
                  <td>{s.scores.join(', ')}</td><td>{s.best_score ?? '—'}</td><td>{formatDate(s.last_submitted_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h5>Từng câu hỏi</h5>
          <table className="table table-sm bg-white">
            <thead><tr><th>#</th><th>Câu hỏi</th><th>Số lượt trả lời</th><th>Tỉ lệ đúng</th></tr></thead>
            <tbody>
              {data.questions.map((q) => (
                <tr key={q.question_id} className={q.correct_rate !== null && q.correct_rate < 0.5 ? 'table-warning' : ''}>
                  <td>{q.order_index + 1}</td><td>{q.text}</td><td>{q.answered}</td>
                  <td>{q.correct_rate === null ? '—' : `${Math.round(q.correct_rate * 100)}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
