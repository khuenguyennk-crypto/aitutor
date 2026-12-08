import json
import logging
from datetime import date, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import ai
import clients
import nlp
import rag
from db import SessionLocal
from http_client import ServiceError, raise_service_error
from models import Conversation, Message
from security import CurrentUser, fail, get_current_user

router = APIRouter(tags=["Chat"])
logger = logging.getLogger("chat")

TYPES = ("qa", "claim", "chitchat", "exam", "quiz")
NO_EXAM = "Hiện chưa có lịch thi trong hệ thống, vui lòng liên hệ phòng đào tạo."
EXAM_HINT = "Nếu bạn muốn hỏi kiến thức trong tài liệu, hãy hỏi lại cụ thể hơn."


class StreamIn(BaseModel):
    content: str
    conversation_id: int | None = None
    course_id: int | None = None


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def chitchat_reply(text: str) -> str:
    if "cảm ơn" in text or "cám ơn" in text or "thank" in text:
        return "Không có gì! Bạn cứ hỏi tiếp nhé."
    if "chào" in text or "hi" in text.split() or "hello" in text:
        return "Chào bạn! Bạn muốn hỏi gì về môn học?"
    return "Vâng, bạn cần gì cứ hỏi nhé."


def route_from_ai(data: dict, message: str) -> dict:
    text, _ = nlp.normalize(message)
    kind = data.get("type") if data.get("type") in TYPES else "qa"
    route = {"type": kind, "query": str(data.get("query") or text), "reply": data.get("reply")}
    if kind == "claim":
        claims = []
        for c in data.get("claims") or []:
            if str(c).strip():
                claims.append(str(c))
        if not claims or not nlp.numbers_in(message) <= nlp.numbers_in(" ".join(claims)):
            claims = nlp.claims_of(text)
        route["claims"] = claims
    if kind == "exam":
        route["exam_type"] = data.get("exam_type") if data.get("exam_type") in ("MIDTERM", "FINAL") else None
    if kind == "quiz":
        num = data.get("num")
        route["num"] = int(num) if isinstance(num, (int, float)) else None
        route["scope"] = data.get("scope")
    return route


def exam_answer(user: CurrentUser, acc: dict, exam_type) -> str:
    if user.is_admin:
        return "Admin xem lịch thi của các lớp trong mục Lịch thi."
    if acc["role_in_course"] == "VISITOR":
        if user.is_teacher:
            return "Bạn không dạy lớp nào của môn này nên không có lịch thi."
        return "Bạn không học môn này nên không có lịch thi."
    rows = clients.exam_sessions(acc["class_ids"], exam_type)
    if not rows:
        return NO_EXAM
    if exam_type is None:
        today = date.today().isoformat()
        upcoming = []
        for r in rows:
            if r["exam_date"] >= today:
                upcoming.append(r)
        if upcoming:
            nearest = upcoming[0]
            for r in upcoming:
                if r["exam_date"] < nearest["exam_date"]:
                    nearest = r
            period_id = nearest["period_id"]
        else:
            newest = rows[0]
            for r in rows:
                if (r["period_created_at"] or "") > (newest["period_created_at"] or ""):
                    newest = r
            period_id = newest["period_id"]
        same_period = []
        for r in rows:
            if r["period_id"] == period_id:
                same_period.append(r)
        rows = same_period
    class_ids = []
    for r in rows:
        class_ids.append(r["class_id"])
    info = clients.classes_info(class_ids)
    lines = ["| Môn | Lớp | Kỳ thi | Ngày |", "|---|---|---|---|"]
    for r in rows:
        c = info.get(r["class_id"], {})
        day = datetime.fromisoformat(r["exam_date"]).strftime("%d/%m/%Y")
        lines.append(f"| {c.get('course_name', '')} | {c.get('code', '')} | {r['period_name']} | {day} |")
    return "\n".join(lines) + "\n\n" + EXAM_HINT


@router.post("/api/chat/stream/")
def chat_stream(body: StreamIn, user: CurrentUser = Depends(get_current_user)):
    content = (body.content or "").strip()
    if not content:
        fail(400, "EMPTY_MESSAGE", "Tin nhắn trống")
    if len(content) > 2000:
        fail(400, "MESSAGE_TOO_LONG", "Tin nhắn quá dài (tối đa 2000 ký tự)")

    db = SessionLocal()
    try:
        if body.conversation_id:
            conv = db.get(Conversation, body.conversation_id)
            if conv is None or conv.user_id != user.id:
                fail(404, "CONVERSATION_NOT_FOUND", "Không tìm thấy hội thoại")
        else:
            if not body.course_id:
                fail(400, "COURSE_REQUIRED", "Hãy chọn môn trước khi hỏi")
            try:
                acc = clients.access(user.id, user.role, body.course_id)
            except ServiceError as exc:
                raise_service_error(exc)
            if not acc["exists"]:
                fail(404, "COURSE_NOT_FOUND", "Không tìm thấy môn học")
            conv = Conversation(user_id=user.id, course_id=body.course_id)
            db.add(conv)
            db.commit()
            db.refresh(conv)
        conversation_id = conv.conversation_id
    finally:
        db.close()

    return StreamingResponse(chat_events(conversation_id, user, content), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def chat_events(conversation_id: int, user: CurrentUser, content: str):
    db = SessionLocal()
    try:
        conv = db.get(Conversation, conversation_id)
        recent = (db.query(Message).filter_by(conversation_id=conversation_id)
                  .order_by(Message.message_id.desc()).limit(10).all())
        history = []
        for m in reversed(recent):
            history.append({"role": m.role, "content": m.content})

        db.add(Message(conversation_id=conversation_id, role="user", content=content))
        if not history:
            conv.title = content[:60]
        conv.updated_at = datetime.now()
        db.commit()

        yield sse("status", {"step": "Đang xử lý tin nhắn…"})
        route = nlp.classify_by_rules(content, has_history=bool(history))
        if route is None:
            route = route_from_ai(ai.classify(content, history), content)

        acc = clients.access(user.id, user.role, conv.course_id)
        answer = {"content": "", "sources": [], "verification": None, "quiz_id": None}

        if route["type"] == "chitchat":
            answer["content"] = route.get("reply") or chitchat_reply(route["query"])

        elif route["type"] == "exam":
            yield sse("status", {"step": "Đang tra lịch thi…"})
            answer["content"] = exam_answer(user, acc, route.get("exam_type"))

        elif route["type"] == "quiz":
            for event, data in quiz_flow(user, conv, acc, route, answer):
                yield sse(event, data)

        else:
            flow = rag.run(conv.course_id, acc["class_ids"], route["type"], route["query"], content,
                           route.get("claims") or [], history)
            for event, data in flow:
                if event == "status":
                    yield sse("status", {"step": data})
                else:
                    answer.update(data)

        msg = Message(
            conversation_id=conversation_id, role="assistant", content=answer["content"],
            sources=json.dumps(answer["sources"], ensure_ascii=False) if answer["sources"] else None,
            verification=json.dumps(answer["verification"], ensure_ascii=False) if answer["verification"] else None,
            quiz_id=answer["quiz_id"],
        )
        db.add(msg)
        conv.updated_at = datetime.now()
        db.commit()
        yield sse("answer", {"message_id": msg.message_id, "content": msg.content,
                             "sources": answer["sources"], "quiz_id": answer["quiz_id"]})
        yield sse("done", {"conversation_id": conversation_id})
    except ServiceError:
        yield sse("error", {"message": "Dịch vụ nội bộ đang lỗi, vui lòng thử lại sau."})
        yield sse("done", {"conversation_id": conversation_id})
    except Exception:
        logger.exception("Lỗi khi xử lý tin nhắn")
        yield sse("error", {"message": "Có lỗi xảy ra, vui lòng thử lại."})
        yield sse("done", {"conversation_id": conversation_id})
    finally:
        db.close()


def quiz_flow(user: CurrentUser, conv: Conversation, acc: dict, route: dict, answer: dict):
    if not user.is_student:
        answer["content"] = "Bạn hãy tạo quiz cho lớp ở mục Quiz."
        return
    num = route.get("num") or 10
    note = ""
    if num < 5:
        num, note = 5, " Mỗi lần tạo tối thiểu 5 câu nên mình tạo 5 câu."
    elif num > 20:
        num, note = 20, " Mỗi lần tạo tối đa 20 câu nên mình tạo 20 câu."
    scope = route.get("scope") or route["query"]

    yield "status", {"step": "Đang tạo quiz…", "done": 0, "total": num}
    body = {"user_id": user.id, "course_id": conv.course_id, "class_ids": acc["class_ids"],
            "scope": scope, "num_questions": num}
    answer["content"] = "Không tạo được quiz, vui lòng thử lại."
    for event, data in clients.practice_quiz_stream(body):
        if event == "status":
            yield "status", data
        elif event == "done":
            count = data["num_questions"]
            text = f"Đã tạo quiz '{data['title']}' ({count} câu).{note}"
            if count < data.get("requested", count):
                text += f" Chỉ có {count}/{data['requested']} câu đạt kiểm tra nguồn."
            answer["content"] = text
            answer["quiz_id"] = data["quiz_id"]
            yield "quiz_created", {"quiz_id": data["quiz_id"], "title": data["title"], "num_questions": count}
        elif event == "error":
            answer["content"] = data.get("message", answer["content"])
