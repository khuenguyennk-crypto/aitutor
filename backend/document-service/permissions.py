from sqlalchemy.orm import Session

from models import Document, DocumentClass
from security import CurrentUser, fail

FULL = "FULL"
PARTIAL = "PARTIAL"
NONE = "NONE"


def linked_class_ids(db: Session, document_id: int) -> list:
    class_ids = []
    for r in db.query(DocumentClass).filter_by(document_id=document_id).all():
        class_ids.append(r.class_id)
    return class_ids


def manage_level(doc: Document, user: CurrentUser, linked: list, teaching_ids: set) -> str:
    if user.is_admin:
        return FULL
    if doc.scope != "CLASS" or not user.is_teacher:
        return NONE
    if not linked:
        return FULL if doc.created_by_id == user.id else NONE
    mine = []
    for c in linked:
        if c in teaching_ids:
            mine.append(c)
    if len(mine) == len(linked):
        return FULL
    if mine:
        return PARTIAL
    return NONE


def check_read(doc: Document, user: CurrentUser, access: dict, linked: list, download: bool):
    teaching = set(access["class_ids"]) if user.is_teacher else set()

    if doc.scope == "CORE":
        if download and user.is_student and access["role_in_course"] != "STUDENT":
            fail(403, "DOWNLOAD_FORBIDDEN", "Bạn không học môn này nên chỉ xem trực tuyến, không tải được")
        return

    if user.is_admin:
        if download:
            fail(403, "DOWNLOAD_FORBIDDEN", "Admin xem được tài liệu lớp nhưng không tải")
        return

    level = manage_level(doc, user, linked, teaching)
    if level == FULL:
        return

    my_classes = set(access["class_ids"])
    my_active = set(access["active_class_ids"])
    shared = set(linked) & my_classes
    if not doc.is_public or not shared:
        fail(404, "DOCUMENT_NOT_FOUND", "Không tìm thấy tài liệu")
    if not shared & my_active:
        fail(403, "CLASS_ENDED", "Lớp đã kết thúc, tài liệu không còn xem được")
