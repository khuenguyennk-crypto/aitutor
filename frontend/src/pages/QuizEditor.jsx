import {useEffect, useState} from 'react';
import {useParams} from 'react-router-dom';
import {quizzesApi} from '../api/index.js';
import {AuthImage, BackButton, ErrorAlert, Loading} from '../components/common.jsx';
import {QuizShareModal} from './Quizzes.jsx';

const LETTERS = 'ABCDEF';

function emptyQuestion() {
  return {text: '', options: ['', '', '', ''], answer: 0, explanation: '', image_path: null};
}

export default function QuizEditor() {
  const {quizId} = useParams();
  const [quiz, setQuiz] = useState(null);
  const [title, setTitle] = useState('');
  const [questions, setQuestions] = useState([]);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState('');
  const [sharing, setSharing] = useState(false);

  function load() {
    quizzesApi.get(quizId).then((q) => {
      setQuiz(q);
      setTitle(q.title);
      setQuestions(q.questions);
    }).catch(setError);
  }
  useEffect(load, [quizId]);

  if (!quiz) return error ? <ErrorAlert error={error} /> : <Loading />;
  const locked = quiz.has_attempts || quiz.manage !== 'FULL';

  function update(index, patch) {
    setQuestions(questions.map((q, i) => (i === index ? {...q, ...patch} : q)));
    setSaved('');
  }

  function setOption(index, j, value) {
    const options = [...questions[index].options];
    options[j] = value;
    update(index, {options});
  }

  function removeOption(index, j) {
    const q = questions[index];
    const options = q.options.filter((_, k) => k !== j);
    let answer = q.answer;
    if (answer === j) answer = 0;
    else if (answer > j) answer -= 1;
    update(index, {options, answer});
  }

  async function uploadImage(index, file) {
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      setError(new Error('Ảnh lớn hơn 5 MB'));
      return;
    }
    const form = new FormData();
    form.append('file', file);
    try {
      const data = await quizzesApi.uploadImage(quizId, form);
      update(index, {image_path: data.image_path});
    } catch (err) {
      setError(err);
    }
  }

  async function save() {
    setError(null);
    try {
      if (title.trim() && title !== quiz.title) await quizzesApi.update(quizId, {title});
      await quizzesApi.saveQuestions(quizId, questions.map((q) => ({
        text: q.text, options: q.options, answer: q.answer, explanation: q.explanation || '', image_path: q.image_path,
        source_chunk_id: q.source_chunk_id, source_label: q.source_label, source_text: q.source_text, evidence_text: q.evidence_text,
      })));
      setSaved('Đã lưu.');
      load();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div style={{maxWidth: 900}}>
      <BackButton to={`/quizzes?course=${quiz.course_id}`}>Danh sách quiz</BackButton>
      <div className="d-flex gap-2 align-items-center mb-3">
        <input className="form-control form-control-lg" value={title} disabled={locked} onChange={(e) => { setTitle(e.target.value); setSaved(''); }} />
        <span className={`badge ${quiz.is_public ? 'bg-success' : 'bg-secondary'}`}>{quiz.is_public ? 'Public' : 'Nháp'}</span>
        <button type="button" className="btn btn-outline-success text-nowrap" onClick={() => setSharing(true)}>Public / lớp</button>
      </div>
      {quiz.has_attempts && <div className="alert alert-info">Quiz đã có SV làm, không sửa câu hỏi được nữa.</div>}
      <ErrorAlert error={error} onClose={() => setError(null)} />

      {questions.map((q, i) => (
        <div className="card mb-3" key={q.question_id || `new-${i}`}>
          <div className="card-body">
            <div className="d-flex justify-content-between mb-2">
              <b>Câu {i + 1}</b>
              {!locked && <button type="button" className="btn btn-sm btn-outline-danger" onClick={() => setQuestions(questions.filter((_, k) => k !== i))}>Xoá câu</button>}
            </div>
            <textarea className="form-control mb-2" rows={2} placeholder="Nội dung câu hỏi" value={q.text} disabled={locked} onChange={(e) => update(i, {text: e.target.value})} />
            {q.image_path && <div className="mb-2"><AuthImage path={quizzesApi.imagePath(q.image_path)} className="quiz-image" /></div>}
            {!locked && (
              <div className="mb-2 d-flex gap-2 align-items-center">
                <label className="btn btn-sm btn-outline-secondary mb-0">
                  {q.image_path ? 'Đổi ảnh' : 'Thêm ảnh'}
                  <input type="file" accept=".png,.jpg,.jpeg" hidden onChange={(e) => uploadImage(i, e.target.files[0])} />
                </label>
                {q.image_path && <button type="button" className="btn btn-sm btn-link text-danger" onClick={() => update(i, {image_path: null})}>Bỏ ảnh</button>}
              </div>
            )}
            {q.options.map((opt, j) => (
              <div className="input-group mb-1" key={j}>
                <span className="input-group-text">
                  <input type="radio" className="form-check-input mt-0 me-2" name={`ans-${i}`} checked={q.answer === j} disabled={locked} onChange={() => update(i, {answer: j})} />
                  {LETTERS[j]}
                </span>
                <input className="form-control" value={opt} disabled={locked} onChange={(e) => setOption(i, j, e.target.value)} />
                {!locked && q.options.length > 2 && <button type="button" className="btn btn-outline-secondary" onClick={() => removeOption(i, j)}>×</button>}
              </div>
            ))}
            {!locked && q.options.length < 6 && <button type="button" className="btn btn-sm btn-link px-0" onClick={() => update(i, {options: [...q.options, '']})}>+ Thêm lựa chọn</button>}
            <input className="form-control mt-2" placeholder="Giải thích (không bắt buộc)" value={q.explanation || ''} disabled={locked} onChange={(e) => update(i, {explanation: e.target.value})} />
            {q.source_label && (
              <div className="small text-muted mt-2">Nguồn: {q.source_label}{q.evidence_text && <> · Bằng chứng: “{q.evidence_text}”</>}</div>
            )}
          </div>
        </div>
      ))}

      {!locked && (
        <div className="d-flex gap-2 align-items-center mb-5">
          <button type="button" className="btn btn-outline-primary" onClick={() => setQuestions([...questions, emptyQuestion()])}>+ Thêm câu hỏi</button>
          <button type="button" className="btn btn-primary" onClick={save}>Lưu câu hỏi</button>
          <span className="text-success">{saved}</span>
        </div>
      )}
      {sharing && <QuizShareModal quiz={quiz} onClose={() => setSharing(false)} onSaved={() => { setSharing(false); load(); }} />}
    </div>
  );
}
