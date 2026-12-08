import os
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

import clients
from db import get_db
from http_client import ServiceError, raise_service_error
from models import Chunk, Document, DocumentClass
from permissions import FULL, NONE, PARTIAL, check_read, linked_class_ids, manage_level
from processing import ALLOWED_TYPES, process_document, remove_files
from security import CurrentUser, fail, get_current_user

router = APIRouter(prefix="/api/documents", tags=["Tài liệu"])

UPLOAD_DIR = "uploads"
MAX_SIZE = 20 * 1024 * 1024
STUCK_MINUTES = 5


class SharingIn(BaseModel):
    is_public: bool
    class_ids: list[int] = []


def get_doc(db: Session, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        fail(404, "DOCUMENT_NOT_FOUND", "Không tìm thấy tài liệu")
    return doc


def access_of(user: CurrentUser, course_id: int) -> dict:
    try:
        return clients.access(user, course_id)
    except ServiceError as exc:
        raise_service_error(exc)


def doc_to_dict(doc: Document, linked: list, classes: dict, manage: str, can_download: bool) -> dict:
    class_list = []
    for cid in linked:
        info = classes.get(cid, {})
        class_list.append({"class_id": cid, "code": info.get("code"), "status": info.get("status")})
    return {
        "document_id": doc.document_id,
        "course_id": doc.course_id,
        "scope": doc.scope,
        "title": doc.title,
        "original_name": doc.original_name,
        "file_type": doc.file_type,
        "file_size": doc.file_size,
        "uploaded_by_name": doc.uploaded_by_name,
        "is_public": doc.is_public,
        "status": doc.status,
        "progress": doc.progress,
        "error_message": doc.error_message,
        "chunk_count": doc.chunk_count,
        "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
        "classes": class_list,
        "manage": manage,
        "can_download": can_download,
    }


@router.get("/")
def list_documents(
    course: int = Query(default=None),
    scope: str = Query(default=None),
    class_id: int = Query(default=None, alias="class"),
    all_courses: bool = Query(default=False),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        my = clients.user_classes(user)
    except ServiceError as exc:
        raise_service_error(exc)

    q = db.query(Document)
    if course:
        q = q.filter(Document.course_id == course)
    if scope:
        q = q.filter(Document.scope == scope)
    docs = q.order_by(Document.uploaded_at.desc()).all()

    links = {}
    if docs:
        doc_ids = []
        for d in docs:
            doc_ids.append(d.document_id)
        for r in db.query(DocumentClass).filter(DocumentClass.document_id.in_(doc_ids)).all():
            links.setdefault(r.document_id, []).append(r.class_id)

    learning = my["learning"]
    teaching = my["teaching"]
    learning_courses, learning_active = set(), set()
    for c in learning:
        learning_courses.add(c["course_id"])
        if c["status"] == "ACTIVE":
            learning_active.add(c["class_id"])
    teaching_ids, teaching_courses = set(), set()
    for c in teaching:
        teaching_ids.add(c["class_id"])
        teaching_courses.add(c["course_id"])

    kept = []
    for doc in docs:
        linked = links.get(doc.document_id, [])
        if class_id and class_id not in linked:
            continue
        manage, can_download = NONE, True
        if user.is_student:
            if doc.scope == "CORE":
                if doc.course_id not in learning_courses and not all_courses:
                    continue
                can_download = doc.course_id in learning_courses
            elif not (doc.is_public and set(linked) & learning_active):
                continue
        elif user.is_teacher:
            manage = manage_level(doc, user, linked, teaching_ids)
            if doc.scope == "CORE":
                if doc.course_id not in teaching_courses and not all_courses:
                    continue
            elif manage == NONE:
                continue
        else:
            manage = FULL
            can_download = doc.scope == "CORE"
        kept.append((doc, linked, manage, can_download))

    try:
        all_class_ids = []
        for _, linked, _, _ in kept:
            for cid in linked:
                all_class_ids.append(cid)
        classes = clients.classes_info(all_class_ids)
    except ServiceError:
        classes = {}
    result = []
    for d, linked, manage, dl in kept:
        result.append(doc_to_dict(d, linked, classes, manage, dl))
    return result


@router.post("/", status_code=201)
async def upload_document(
    background: BackgroundTasks,
    course: int = Form(...),
    scope: str = Form(...),
    title: str = Form(default=""),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if scope not in ("CORE", "CLASS"):
        fail(400, "INVALID_SCOPE", "Loại tài liệu không hợp lệ")
    access = access_of(user, course)
    if not access["exists"]:
        fail(404, "COURSE_NOT_FOUND", "Không tìm thấy môn học")
    if scope == "CORE" and not user.is_admin:
        fail(403, "FORBIDDEN", "Chỉ Admin được upload giáo trình")
    if scope == "CLASS" and not (user.is_teacher and access["active_class_ids"]):
        fail(403, "FORBIDDEN", "Bạn chỉ được upload tài liệu cho môn có lớp mình đang dạy")

    content = await file.read()
    if len(content) > MAX_SIZE:
        fail(413, "FILE_TOO_LARGE", "File lớn hơn 20 MB")

    original = file.filename or "tai_lieu"
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}.{ext or 'bin'}")
    with open(path, "wb") as f:
        f.write(content)

    doc = Document(
        course_id=course,
        scope=scope,
        uploaded_by_name=user.name,
        created_by_id=user.id if scope == "CLASS" else None,
        is_public=False,
        title=(title or "").strip() or original.rsplit(".", 1)[0],
        file_path=path,
        original_name=original,
        file_type=ext,
        file_size=len(content),
        status="PROCESSING",
        progress=0,
        progress_updated_at=datetime.now(),
    )
    if ext not in ALLOWED_TYPES:
        doc.status = "FAILED"
        doc.error_message = "Sai định dạng: chỉ đọc được PDF, DOCX, TXT"
    db.add(doc)
    db.commit()
    db.refresh(doc)

    if doc.status == "PROCESSING":
        background.add_task(process_document, doc.document_id)
    return doc_to_dict(doc, [], {}, FULL, True)


@router.put("/{document_id}/sharing")
def update_sharing(document_id: int, body: SharingIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_doc(db, document_id)
    if doc.scope != "CLASS" or not user.is_teacher:
        fail(403, "FORBIDDEN", "Chỉ GV quản lý cờ public của tài liệu lớp")
    access = access_of(user, doc.course_id)
    teaching_all = set(access["class_ids"])
    teaching_active = set(access["active_class_ids"])
    linked = set(linked_class_ids(db, document_id))
    level = manage_level(doc, user, list(linked), teaching_all)
    if level == NONE:
        fail(403, "FORBIDDEN", "Bạn không quản lý tài liệu này")

    requested = set(body.class_ids)
    to_add = requested - linked
    if to_add - teaching_active:
        fail(400, "INVALID_CLASS", "Bạn chỉ được chọn lớp mình dạy (đang hoạt động)")
    if level == PARTIAL and (to_add or body.is_public != doc.is_public):
        fail(403, "PARTIAL_MANAGER", "Tài liệu còn gắn lớp của GV khác: bạn chỉ gỡ được lớp mình")

    others = linked - teaching_all
    new_set = others | (requested & teaching_all)
    if body.is_public and not new_set:
        fail(400, "NO_CLASS", "Bật public phải chọn ít nhất 1 lớp")

    db.query(DocumentClass).filter(DocumentClass.document_id == document_id,
                                   DocumentClass.class_id.in_(list(linked - new_set) or [0])).delete(synchronize_session=False)
    for cid in new_set - linked:
        db.add(DocumentClass(document_id=document_id, class_id=cid))

    if not new_set:
        doc.is_public = False
        if doc.created_by_id is None:
            db.commit()
            remove_files(doc)
            db.delete(doc)
            db.commit()
            return {"deleted": True}
    elif level == FULL:
        doc.is_public = body.is_public
    db.commit()
    return {"deleted": False, "is_public": doc.is_public, "class_ids": sorted(new_set)}


def read_check(document_id: int, user: CurrentUser, db: Session, download: bool) -> Document:
    doc = get_doc(db, document_id)
    access = access_of(user, doc.course_id)
    check_read(doc, user, access, linked_class_ids(db, document_id), download)
    return doc


@router.get("/{document_id}/view")
def view_document(document_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = read_check(document_id, user, db, download=False)
    if doc.file_type == "pdf" and os.path.exists(doc.file_path):
        return FileResponse(doc.file_path, media_type="application/pdf",
                            headers={"Content-Disposition": "inline"})
    chunks = db.query(Chunk).filter_by(document_id=document_id).order_by(Chunk.vector_index).all()
    if not chunks:
        fail(400, "NOT_READY", "Tài liệu chưa đọc xong hoặc đọc bị lỗi")
    text = chunks[0].text
    for c in chunks[1:]:
        text += c.text[200:]
    return PlainTextResponse(text)


@router.get("/{document_id}/download")
def download_document(document_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = read_check(document_id, user, db, download=True)
    if not os.path.exists(doc.file_path):
        fail(404, "FILE_MISSING", "Không tìm thấy file gốc")
    return FileResponse(doc.file_path, filename=doc.original_name or os.path.basename(doc.file_path))


def check_full(doc: Document, user: CurrentUser, db: Session):
    if user.is_admin:
        return
    if doc.scope == "CORE":
        fail(403, "FORBIDDEN", "Chỉ Admin được thao tác với giáo trình")
    access = access_of(user, doc.course_id)
    level = manage_level(doc, user, linked_class_ids(db, doc.document_id), set(access["class_ids"]))
    if level != FULL:
        fail(403, "FORBIDDEN", "Bạn không có quyền với tài liệu này")


@router.delete("/{document_id}/", status_code=204)
def delete_document(document_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_doc(db, document_id)
    check_full(doc, user, db)
    remove_files(doc)
    db.delete(doc)
    db.commit()
    return Response(status_code=204)


@router.post("/{document_id}/process/")
def reprocess_document(document_id: int, background: BackgroundTasks, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_doc(db, document_id)
    check_full(doc, user, db)
    if doc.file_type not in ALLOWED_TYPES:
        fail(400, "INVALID_TYPE", "Sai định dạng, không đọc được")
    if doc.status == "PROCESSING":
        last = doc.progress_updated_at or doc.uploaded_at
        if last and datetime.now() - last < timedelta(minutes=STUCK_MINUTES):
            fail(409, "PROCESSING", "Tài liệu đang được đọc, vui lòng đợi.")
    doc.status = "PROCESSING"
    doc.progress = 0
    doc.error_message = None
    doc.progress_updated_at = datetime.now()
    db.commit()
    background.add_task(process_document, document_id)
    return {"status": "PROCESSING"}
