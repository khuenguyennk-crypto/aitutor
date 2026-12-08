import json
import os
import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

import clients
from common import (FULL, IMAGE_DIR, NONE, PARTIAL, access, delete_attempts, delete_quiz, get_quiz, has_attempts,
                    level_of, linked_class_ids, manage_level, question_to_dict, quiz_to_dict)
from db import get_db
from generator import run_generation
from http_client import ServiceError, raise_service_error
from models import Attempt, AttemptAnswer, Question, Quiz, QuizClass
from security import CurrentUser, fail, get_current_user

router = APIRouter(prefix="/api/quizzes", tags=["Quiz"])

MAX_IMAGE = 5 * 1024 * 1024
MIN_AI, MAX_AI = 5, 20


class QuizIn(BaseModel):
    course: int
    title: str
    scope: str = ""


class QuizUpdate(BaseModel):
    title: str | None = None
    scope: str | None = None


class SharingIn(BaseModel):
    is_public: bool
    class_ids: list[int] = []
    confirm: bool = False


class QuestionIn(BaseModel):
    text: str
    options: list[str]
    answer: int
    explanation: str = ""
    image_path: str | None = None
    source_chunk_id: int | None = None
    source_label: str | None = None
    source_text: str | None = None
    evidence_text: str | None = None


class GenerateIn(BaseModel):
    course: int
    scope: str
    num_questions: int = 10
    class_ids: list[int] = []
    title: str = ""


def my_classes(user: CurrentUser) -> dict:
    try:
        return clients.user_classes(user)
    except ServiceError as exc:
        raise_service_error(exc)


def question_counts(db: Session, quiz_ids: list) -> dict:
    if not quiz_ids:
        return {}
    rows = db.query(Question.quiz_id, func.count(Question.question_id)).filter(Question.quiz_id.in_(quiz_ids)).group_by(Question.quiz_id).all()
    return dict(rows)


@router.get("/")
def list_quizzes(
    course: int = Query(default=None),
    class_id: int = Query(default=None, alias="class"),
    kind: str = Query(default=None),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Quiz)
    if course:
        q = q.filter(Quiz.course_id == course)
    if user.is_student:
        kind = kind or "PRACTICE"
    elif kind == "PRACTICE":
        return []
    else:
        kind = "TEACHER"
    q = q.filter(Quiz.kind == kind)
    if user.is_student and kind == "PRACTICE":
        q = q.filter(Quiz.owner_id == user.id)
    quizzes = q.order_by(Quiz.created_at.desc()).all()

    links = {}
    quiz_ids = []
    for x in quizzes:
        quiz_ids.append(x.quiz_id)
    for r in db.query(QuizClass).filter(QuizClass.quiz_id.in_(quiz_ids or [0])).all():
        links.setdefault(r.quiz_id, []).append(r.class_id)

    my = my_classes(user) if not user.is_admin else {"teaching": [], "learning": []}
    learning_ids = set()
    for c in my["learning"]:
        learning_ids.add(c["class_id"])
    teaching_ids = set()
    for c in my["teaching"]:
        teaching_ids.add(c["class_id"])

    kept = []
    for quiz in quizzes:
        linked = links.get(quiz.quiz_id, [])
        if class_id and class_id not in linked:
            continue
        manage = NONE
        if user.is_student and kind == "TEACHER":
            if not (quiz.is_public and set(linked) & learning_ids):
                continue
        elif user.is_teacher:
            manage = manage_level(quiz, user, linked, teaching_ids)
            if manage == NONE:
                continue
        elif user.is_admin:
            manage = FULL
        kept.append((quiz, linked, manage))

    try:
        all_class_ids = []
        for _, linked, _ in kept:
            for cid in linked:
                all_class_ids.append(cid)
        info = clients.classes_info(all_class_ids)
    except ServiceError:
        info = {}
    kept_ids = []
    for x, _, _ in kept:
        kept_ids.append(x.quiz_id)
    counts = question_counts(db, kept_ids)

    result = []
    for quiz, linked, manage in kept:
        classes = []
        for c in linked:
            class_info = info.get(c, {})
            classes.append({"class_id": c, "code": class_info.get("code"), "status": class_info.get("status")})
        item = quiz_to_dict(quiz, counts.get(quiz.quiz_id, 0), classes)
        item["manage"] = manage
        if user.is_student:
            attempts = db.query(Attempt).filter_by(quiz_id=quiz.quiz_id, student_id=user.id).all()
            submitted = []
            in_progress = False
            best_score = None
            for a in attempts:
                if a.status == "SUBMITTED":
                    submitted.append(a)
                    if best_score is None or a.score > best_score:
                        best_score = a.score
                elif a.status == "IN_PROGRESS":
                    in_progress = True
            if in_progress:
                item["my_status"] = "Đang làm"
            elif submitted:
                item["my_status"] = "Đã nộp"
            else:
                item["my_status"] = "Chưa làm"
            item["best_score"] = best_score
        else:
            item["has_attempts"] = has_attempts(db, quiz.quiz_id)
        result.append(item)
    return result


@router.post("/", status_code=201)
def create_quiz(body: QuizIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.is_teacher:
        fail(403, "FORBIDDEN", "Chỉ GV tạo được quiz cho lớp")
    acc = access(user, body.course)
    if not acc["active_class_ids"]:
        fail(403, "FORBIDDEN", "Bạn không có lớp đang dạy trong môn này")
    if not body.title.strip():
        fail(400, "TITLE_REQUIRED", "Phải nhập tên quiz")
    quiz = Quiz(course_id=body.course, kind="TEACHER", created_by_id=user.id, created_by_name=user.name,
                title=body.title.strip(), scope=body.scope.strip(), is_public=False)
    db.add(quiz)
    db.commit()
    db.refresh(quiz)
    return quiz_to_dict(quiz, 0)


@router.post("/generate/")
def generate_quiz(body: GenerateIn, user: CurrentUser = Depends(get_current_user)):
    if not MIN_AI <= body.num_questions <= MAX_AI:
        fail(400, "INVALID_NUM", f"Số câu phải từ {MIN_AI} đến {MAX_AI}")
    if not body.scope.strip():
        fail(400, "SCOPE_REQUIRED", "Phải nhập phạm vi (vd: chương 2)")
    acc = access(user, body.course)
    if not acc["exists"]:
        fail(404, "COURSE_NOT_FOUND", "Không tìm thấy môn học")
    scope = body.scope.strip()
    title = body.title.strip() or f"Ôn tập {scope}"

    if user.is_student:
        job = {"kind": "PRACTICE", "owner_id": user.id, "source_class_ids": acc["class_ids"], "match": "any",
               "link_class_ids": []}
    elif user.is_teacher:
        if not acc["active_class_ids"]:
            fail(403, "FORBIDDEN", "Bạn không có lớp đang dạy trong môn này")
        chosen = sorted(set(body.class_ids))
        if set(chosen) - set(acc["active_class_ids"]):
            fail(400, "INVALID_CLASS", "Bạn chỉ được chọn lớp mình dạy (đang hoạt động)")
        job = {"kind": "TEACHER", "created_by_id": user.id, "created_by_name": user.name,
               "source_class_ids": chosen, "match": "all", "link_class_ids": chosen}
    else:
        fail(403, "FORBIDDEN", "Admin không tạo quiz")
    job.update(course_id=body.course, title=title, scope=scope, num=body.num_questions)
    return StreamingResponse(run_generation(job), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/images/{name}")
def get_image(name: str, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    name = os.path.basename(name)
    question = db.query(Question).filter_by(image_path=name).first()
    if question is None:
        fail(404, "IMAGE_NOT_FOUND", "Không tìm thấy ảnh")
    quiz = get_quiz(db, question.quiz_id)
    if level_of(db, quiz, user) == NONE:
        check_student_can_take(db, quiz, user)
    path = os.path.join(IMAGE_DIR, name)
    if not os.path.exists(path):
        fail(404, "IMAGE_NOT_FOUND", "Không tìm thấy ảnh")
    return FileResponse(path)


def check_student_can_take(db: Session, quiz: Quiz, user: CurrentUser):
    if not user.is_student:
        fail(403, "FORBIDDEN", "Bạn không có quyền với quiz này")
    if quiz.kind == "PRACTICE":
        if quiz.owner_id != user.id:
            fail(404, "QUIZ_NOT_FOUND", "Không tìm thấy quiz")
        return None
    acc = access(user, quiz.course_id)
    shared = set(linked_class_ids(db, quiz.quiz_id)) & set(acc["class_ids"])
    if not quiz.is_public or not shared:
        fail(404, "QUIZ_NOT_FOUND", "Không tìm thấy quiz")
    active = shared & set(acc["active_class_ids"])
    return sorted(active or shared)[0]


@router.get("/{quiz_id}/")
def quiz_detail(quiz_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    level = level_of(db, quiz, user)
    if level == NONE:
        check_student_can_take(db, quiz, user)
    questions = db.query(Question).filter_by(quiz_id=quiz_id).order_by(Question.order_index).all()
    linked = linked_class_ids(db, quiz_id)
    try:
        info = clients.classes_info(linked)
    except ServiceError:
        info = {}
    classes = []
    for c in linked:
        class_info = info.get(c, {})
        classes.append({"class_id": c, "code": class_info.get("code"), "status": class_info.get("status")})
    data = quiz_to_dict(quiz, len(questions), classes)
    data["manage"] = level
    data["has_attempts"] = has_attempts(db, quiz_id)
    question_list = []
    for q in questions:
        question_list.append(question_to_dict(q, with_answer=level == FULL))
    data["questions"] = question_list
    return data


@router.patch("/{quiz_id}/")
def update_quiz(quiz_id: int, body: QuizUpdate, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    if level_of(db, quiz, user) != FULL:
        fail(403, "FORBIDDEN", "Bạn không có quyền sửa quiz này")
    if body.title is not None and body.title.strip():
        quiz.title = body.title.strip()
    if body.scope is not None:
        quiz.scope = body.scope.strip()
    db.commit()
    return quiz_to_dict(quiz, 0)


@router.delete("/{quiz_id}/", status_code=204)
def remove_quiz(quiz_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    if quiz.kind == "PRACTICE":
        if quiz.owner_id != user.id:
            fail(403, "FORBIDDEN", "Bạn chỉ xoá được quiz tự ôn của mình")
    elif level_of(db, quiz, user) != FULL:
        fail(403, "FORBIDDEN", "Bạn không có quyền xoá quiz này")
    delete_quiz(db, quiz)
    db.commit()
    return Response(status_code=204)


@router.put("/{quiz_id}/sharing")
def update_sharing(quiz_id: int, body: SharingIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    if quiz.kind != "TEACHER" or not user.is_teacher:
        fail(403, "FORBIDDEN", "Chỉ GV quản lý cờ public của quiz")
    acc = access(user, quiz.course_id)
    teaching_all = set(acc["class_ids"])
    teaching_active = set(acc["active_class_ids"])
    linked = set(linked_class_ids(db, quiz_id))
    level = manage_level(quiz, user, list(linked), teaching_all)
    if level == NONE:
        fail(403, "FORBIDDEN", "Bạn không quản lý quiz này")

    requested = set(body.class_ids)
    to_add = requested - linked
    if to_add - teaching_active:
        fail(400, "INVALID_CLASS", "Bạn chỉ được chọn lớp mình dạy (đang hoạt động)")
    if level == PARTIAL and (to_add or body.is_public != quiz.is_public):
        fail(403, "PARTIAL_MANAGER", "Quiz còn gắn lớp của GV khác: bạn chỉ gỡ được lớp mình")

    new_set = (linked - teaching_all) | (requested & teaching_all)
    removed = linked - new_set
    if body.is_public:
        if not new_set:
            fail(400, "NO_CLASS", "Bật public phải chọn ít nhất 1 lớp")
        if db.query(Question).filter_by(quiz_id=quiz_id).count() == 0:
            fail(400, "NO_QUESTION", "Quiz phải có ít nhất 1 câu hỏi mới bật public được")
        if level == FULL and not (new_set & teaching_active):
            fail(400, "NO_ACTIVE_CLASS", "Phải có ít nhất 1 lớp đang hoạt động")

    removed_attempts = db.query(Attempt).filter(Attempt.quiz_id == quiz_id, Attempt.class_id.in_(list(removed) or [0])).all()
    if removed_attempts and not body.confirm:
        fail(409, "HAS_ATTEMPTS", "Lớp bị gỡ đã có SV làm bài; kết quả của lớp đó sẽ bị xoá. Bạn có chắc không?")
    removed_ids = []
    for a in removed_attempts:
        removed_ids.append(a.attempt_id)
    delete_attempts(db, removed_ids)

    db.query(QuizClass).filter(QuizClass.quiz_id == quiz_id, QuizClass.class_id.in_(list(removed) or [0])).delete(synchronize_session=False)
    for cid in new_set - linked:
        db.add(QuizClass(quiz_id=quiz_id, class_id=cid))

    if not new_set:
        quiz.is_public = False
        if quiz.created_by_id is None:
            delete_quiz(db, quiz)
            db.commit()
            return {"deleted": True}
    elif level == FULL:
        quiz.is_public = body.is_public
    db.commit()
    return {"deleted": False, "is_public": quiz.is_public, "class_ids": sorted(new_set)}


@router.put("/{quiz_id}/questions/")
def replace_questions(quiz_id: int, body: list[QuestionIn], user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    if level_of(db, quiz, user) != FULL:
        fail(403, "FORBIDDEN", "Bạn không có quyền sửa quiz này")
    if has_attempts(db, quiz_id):
        fail(409, "HAS_ATTEMPTS", "Quiz đã có SV làm, không sửa câu hỏi được nữa")
    for i, q in enumerate(body, start=1):
        options = []
        for o in q.options:
            if o.strip():
                options.append(o.strip())
        if not q.text.strip():
            fail(400, "INVALID_QUESTION", f"Câu {i}: chưa có nội dung")
        if not 2 <= len(options) <= 6:
            fail(400, "INVALID_QUESTION", f"Câu {i}: phải có 2–6 lựa chọn")
        if not 0 <= q.answer < len(options):
            fail(400, "INVALID_QUESTION", f"Câu {i}: đáp án phải nằm trong các lựa chọn")

    db.query(Question).filter_by(quiz_id=quiz_id).delete()
    for i, q in enumerate(body):
        options = []
        for o in q.options:
            if o.strip():
                options.append(o.strip())
        db.add(Question(
            quiz_id=quiz_id, order_index=i, text=q.text.strip(),
            options=json.dumps(options, ensure_ascii=False),
            answer=q.answer, explanation=q.explanation.strip(), image_path=q.image_path or None,
            source_chunk_id=q.source_chunk_id, source_label=q.source_label,
            source_text=q.source_text, evidence_text=q.evidence_text,
        ))
    db.commit()
    return {"question_count": len(body)}


@router.post("/{quiz_id}/images/", status_code=201)
async def upload_image(quiz_id: int, file: UploadFile = File(...), user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    if level_of(db, quiz, user) != FULL:
        fail(403, "FORBIDDEN", "Bạn không có quyền sửa quiz này")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ("png", "jpg", "jpeg"):
        fail(400, "INVALID_IMAGE", "Ảnh phải là PNG hoặc JPG")
    content = await file.read()
    if len(content) > MAX_IMAGE:
        fail(413, "IMAGE_TOO_LARGE", "Ảnh lớn hơn 5 MB")
    os.makedirs(IMAGE_DIR, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(IMAGE_DIR, name), "wb") as f:
        f.write(content)
    return {"image_path": name}


@router.get("/{quiz_id}/results/")
def quiz_results(quiz_id: int, class_id: int = Query(alias="class"), user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    linked = linked_class_ids(db, quiz_id)
    if class_id not in linked:
        fail(404, "CLASS_NOT_LINKED", "Quiz không gắn với lớp này")
    if not user.is_admin:
        if not user.is_teacher or class_id not in set(access(user, quiz.course_id)["class_ids"]):
            fail(403, "FORBIDDEN", "Bạn chỉ xem được kết quả lớp mình dạy")

    attempts = db.query(Attempt).filter_by(quiz_id=quiz_id, class_id=class_id).order_by(Attempt.started_at).all()
    try:
        student_ids = set(clients.class_students(class_id))
        for a in attempts:
            student_ids.add(a.student_id)
        users = clients.users_by_ids(student_ids)
    except ServiceError as exc:
        raise_service_error(exc)

    students = []
    for sid in student_ids:
        mine, submitted, scores = [], [], []
        best_score, last_submitted_at = None, None
        for a in attempts:
            if a.student_id != sid:
                continue
            mine.append(a)
            if a.status == "SUBMITTED":
                submitted.append(a)
                scores.append(a.score)
                if best_score is None or a.score > best_score:
                    best_score = a.score
                if last_submitted_at is None or a.submitted_at > last_submitted_at:
                    last_submitted_at = a.submitted_at
        status = "Đã nộp" if submitted else ("Đang làm" if mine else "Chưa làm")
        u = users.get(sid, {})
        students.append({
            "student_id": sid, "student_code": u.get("student_code"), "full_name": u.get("full_name"),
            "status": status, "submit_count": len(submitted),
            "scores": scores,
            "best_score": best_score,
            "last_submitted_at": last_submitted_at,
            "total": submitted[0].total if submitted else None,
        })
    students.sort(key=lambda s: s["student_code"] or "")

    questions = db.query(Question).filter_by(quiz_id=quiz_id).order_by(Question.order_index).all()
    submitted_ids = []
    for a in attempts:
        if a.status == "SUBMITTED":
            submitted_ids.append(a.attempt_id)
    answers = db.query(AttemptAnswer).filter(AttemptAnswer.attempt_id.in_(submitted_ids or [0])).all()
    stats = []
    for q in questions:
        answered, correct = 0, 0
        for a in answers:
            if a.question_id == q.question_id and a.chosen is not None:
                answered += 1
                if a.is_correct:
                    correct += 1
        stats.append({"question_id": q.question_id, "order_index": q.order_index, "text": q.text,
                      "answered": answered, "correct_rate": round(correct / answered, 3) if answered else None})

    submitted_count, not_started, bests = 0, 0, []
    for s in students:
        if s["status"] == "Đã nộp":
            submitted_count += 1
        elif s["status"] == "Chưa làm":
            not_started += 1
        if s["best_score"] is not None:
            bests.append(s["best_score"])
    return {
        "class_id": class_id,
        "students": students,
        "questions": stats,
        "summary": {
            "submitted": submitted_count,
            "not_started": not_started,
            "average_best": round(sum(bests) / len(bests), 2) if bests else None,
            "question_count": len(questions),
        },
    }
