import {useEffect, useState} from 'react';
import {useNavigate, useParams} from 'react-router-dom';
import {attemptsApi, quizzesApi} from '../api/index.js';
import {AuthImage, ErrorAlert, Loading, formatDate} from '../components/common.jsx';

const LETTERS = 'ABCDEF';

export default function QuizTake() {
  const {quizId, attemptId} = useParams();
  const navigate = useNavigate();
  const [quiz, setQuiz] = useState(null);
  const [history, setHistory] = useState([]);
  const [attempt, setAttempt] = useState(null);
  const [error, setError] = useState(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    if (attemptId) {
      attemptsApi.get(attemptId).then(setAttempt).catch(setError);
      return;
    }
    quizzesApi.get(quizId).then(setQuiz).catch((err) => {
      if (err.status === 404) setMissing(true);
      else setError(err);
    });
    quizzesApi.myAttempts(quizId).then(setHistory).catch(() => {});
  }, [quizId, attemptId]);

  async function start() {
    try {
      setAttempt(await quizzesApi.start(quizId));
    } catch (err) {
      setError(err);
    }
  }

  async function choose(question, index) {
    setAttempt({...attempt, questions: attempt.questions.map((q) => (q.question_id === question.question_id ? {...q, chosen: index} : q))});
    try {
      await attemptsApi.answer(attempt.attempt_id, question.question_id, index);
    } catch (err) {
      setError(err);
    }
  }

  async function submit() {
    const blank = attempt.questions.filter((q) => q.chosen === null).length;
    if (blank && !window.confirm(`Còn ${blank} câu chưa chọn (tính sai). Nộp bài?`)) return;
    try {
      setAttempt(await attemptsApi.submit(attempt.attempt_id));
    } catch (err) {
      setError(err);
    }
  }

  function again() {
    if (attemptId) {
      navigate(`/quizzes/${attempt.quiz_id}/take`);
      return;
    }
    setAttempt(null);
    quizzesApi.myAttempts(quizId).then(setHistory).catch(() => {});
  }

  if (missing) return <div className="alert alert-warning">Quiz không còn tồn tại.</div>;
  if (error && !attempt && !quiz) return <ErrorAlert error={error} />;

  if (!attempt) {
    if (!quiz) return <Loading />;
    return (
      <div style={{maxWidth: 760}}>
        <h4>{quiz.title}</h4>
        <p className="text-muted">{quiz.question_count} câu{quiz.created_by_name ? ` · GV: ${quiz.created_by_name}` : ''}</p>
        <ErrorAlert error={error} onClose={() => setError(null)} />
        <button type="button" className="btn btn-primary mb-4" onClick={start}>
          {history.some((a) => a.status === 'IN_PROGRESS') ? 'Làm tiếp' : 'Bắt đầu'}
        </button>
        {history.length > 0 && (
          <>
            <h6>Các lượt đã làm</h6>
            <table className="table table-sm bg-white">
              <thead><tr><th>Bắt đầu</th><th>Trạng thái</th><th>Điểm</th><th /></tr></thead>
              <tbody>
                {history.map((a) => (
                  <tr key={a.attempt_id}>
                    <td>{formatDate(a.started_at)}</td>
                    <td>{a.status === 'SUBMITTED' ? 'Đã nộp' : 'Đang làm'}</td>
                    <td>{a.score !== null ? `${a.score}/${a.total}` : '—'}</td>
                    <td>{a.status === 'SUBMITTED' && <button type="button" className="btn btn-sm btn-link" onClick={() => navigate(`/quizzes/attempts/${a.attempt_id}`)}>Xem lại</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
    );
  }

  const done = attempt.status === 'SUBMITTED';
  return (
    <div style={{maxWidth: 820}}>
      <h4>{attempt.quiz_title}</h4>
      {done && <div className="alert alert-success fs-5">Điểm: <b>{attempt.score}/{attempt.total}</b></div>}
      <ErrorAlert error={error} onClose={() => setError(null)} />
      {attempt.questions.map((q, i) => (
        <div className={`card mb-3 ${done ? (q.is_correct ? 'border-success' : 'border-danger') : ''}`} key={q.question_id}>
          <div className="card-body">
            <div className="fw-semibold mb-2">Câu {i + 1}. {q.text}</div>
            {q.image_path && <div className="mb-2"><AuthImage path={quizzesApi.imagePath(q.image_path)} className="quiz-image" /></div>}
            {q.options.map((opt, j) => {
              let cls = '';
              if (done && j === q.answer) cls = 'text-success fw-semibold';
              else if (done && j === q.chosen) cls = 'text-danger';
              return (
                <label className={`form-check d-block ${cls}`} key={j}>
                  <input type="radio" className="form-check-input" name={`q-${q.question_id}`} checked={q.chosen === j} disabled={done} onChange={() => choose(q, j)} />
                  <span className="form-check-label">{LETTERS[j]}. {opt}</span>
                </label>
              );
            })}
            {done && (
              <div className="small mt-2 bg-light p-2 rounded">
                <div>{q.is_correct ? 'Đúng' : `Sai – đáp án đúng: ${LETTERS[q.answer]}`}</div>
                {q.explanation && <div>Giải thích: {q.explanation}</div>}
                {q.evidence_text && <div>Bằng chứng: “{q.evidence_text}”</div>}
                {q.source_label && <div className="text-muted">Nguồn: {q.source_label}</div>}
              </div>
            )}
          </div>
        </div>
      ))}
      {done ? (
        <button type="button" className="btn btn-primary mb-5" onClick={again}>Làm lại</button>
      ) : (
        <button type="button" className="btn btn-success mb-5" onClick={submit}>Nộp bài</button>
      )}
    </div>
  );
}
