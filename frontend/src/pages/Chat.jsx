import {useEffect, useRef, useState} from 'react';
import {useNavigate, useParams} from 'react-router-dom';
import {Send} from 'lucide-react';
import {useAuth} from '../AuthContext.jsx';
import {chatApi, coursesApi, documentsApi} from '../api/index.js';
import {openFile} from '../api/http.js';
import RichText from '../components/RichText.jsx';
import {ErrorAlert, sourceLabel} from '../components/common.jsx';

export default function Chat() {
  const {conversationId} = useParams();
  const {user} = useAuth();
  const navigate = useNavigate();
  const [courses, setCourses] = useState([]);
  const [courseId, setCourseId] = useState('');
  const [conversation, setConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [status, setStatus] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const boxRef = useRef(null);
  const skipReload = useRef(false);

  useEffect(() => {
    coursesApi.list(user.role === 'TEACHER' ? {mine: true} : {}).then(setCourses).catch(setError);
  }, [user.role]);

  useEffect(() => {
    if (!conversationId) {
      setConversation(null);
      setMessages([]);
      return;
    }
    if (skipReload.current) {
      skipReload.current = false;
      return;
    }
    chatApi.messages(conversationId)
      .then((data) => {
        setConversation(data.conversation);
        setMessages(data.messages);
      })
      .catch(setError);
  }, [conversationId]);

  useEffect(() => {
    if (boxRef.current) boxRef.current.scrollTop = boxRef.current.scrollHeight;
  }, [messages, status]);

  const activeCourse = conversation ? conversation.course_id : courseId;

  async function send(e) {
    e.preventDefault();
    const content = input.trim();
    if (!content || !activeCourse || sending) return;
    setInput('');
    setError(null);
    setSending(true);
    setMessages((m) => [...m, {message_id: `u${Date.now()}`, role: 'user', content}]);
    const body = conversation ? {content, conversation_id: conversation.conversation_id} : {content, course_id: Number(courseId)};
    try {
      await chatApi.send(body, (event, data) => {
        if (event === 'status') setStatus(data.step);
        if (event === 'answer') setMessages((m) => [...m, {...data, role: 'assistant'}]);
        if (event === 'error') setMessages((m) => [...m, {message_id: `e${Date.now()}`, role: 'assistant', content: data.message}]);
        if (event === 'done' && !conversation) {
          const course = courses.find((c) => c.course_id === Number(courseId));
          setConversation({conversation_id: data.conversation_id, course_id: Number(courseId), course_code: course && course.code, course_name: course && course.name});
          skipReload.current = true;
          navigate(`/chat/${data.conversation_id}`, {replace: true});
        }
      });
    } catch (err) {
      setError(err);
    } finally {
      setStatus('');
      setSending(false);
    }
  }

  function openSource(s) {
    openFile(documentsApi.viewPath(s.document_id)).catch((err) => setError(err));
  }

  return (
    <div>
      <div className="d-flex align-items-center gap-3 mb-3">
        <h4 className="mb-0">{conversation ? (conversation.title || 'Hội thoại') : 'Tạo chat mới'}</h4>
        {conversation ? (
          <span className="badge bg-primary">{conversation.course_code} – {conversation.course_name}</span>
        ) : (
          <select className="form-select w-auto" value={courseId} onChange={(e) => setCourseId(e.target.value)}>
            <option value="">-- Chọn môn --</option>
            {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} – {c.name}</option>)}
          </select>
        )}
      </div>
      <ErrorAlert error={error} onClose={() => setError(null)} />

      <div className="chat-box" ref={boxRef}>
        {!messages.length && <div className="text-muted text-center mt-5">{activeCourse ? 'Hãy đặt câu hỏi về môn học.' : 'Chọn môn ở đầu trang để bắt đầu.'}</div>}
        {messages.map((m) => (
          <div key={m.message_id} className={`bubble ${m.role}`}>
            {m.role === 'assistant' ? <RichText text={m.content} /> : m.content}
            {m.sources && m.sources.length > 0 && (
              <div className="small mt-2 border-top pt-2">
                <div className="fw-semibold">Nguồn tham khảo</div>
                {m.sources.map((s) => (
                  <div key={s.n}>
                    [{s.n}] <button type="button" className="btn btn-link btn-sm p-0" onClick={() => openSource(s)}>{sourceLabel(s)}</button>
                  </div>
                ))}
              </div>
            )}
            {m.quiz_id && (
              <button type="button" className="btn btn-sm btn-success mt-2" onClick={() => navigate(`/quizzes/${m.quiz_id}/take`)}>Mở quiz</button>
            )}
          </div>
        ))}
        {status && <div className="text-muted fst-italic small">{status}</div>}
      </div>

      <form className="d-flex gap-2 mt-3" onSubmit={send}>
        <input className="form-control" value={input} onChange={(e) => setInput(e.target.value)} disabled={!activeCourse || sending}
               placeholder={activeCourse ? 'Nhập câu hỏi...' : 'Hãy chọn môn trước'} maxLength={2000} />
        <button type="submit" className="btn btn-primary" disabled={!activeCourse || sending || !input.trim()} aria-label="Gửi"><Send size={18} /></button>
      </form>
    </div>
  );
}
