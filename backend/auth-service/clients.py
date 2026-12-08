import os

from http_client import call

COURSE_URL = os.getenv("COURSE_URL", "http://course-service:8000")
DOCUMENT_URL = os.getenv("DOCUMENT_URL", "http://document-service:8000")
CHAT_URL = os.getenv("CHAT_URL", "http://chat-service:8000")
QUIZ_URL = os.getenv("QUIZ_URL", "http://quiz-service:8000")


def teacher_has_active_classes(teacher_id: int) -> bool:
    data = call("GET", f"{COURSE_URL}/internal/teachers/{teacher_id}/active-classes")
    return len(data["classes"]) > 0


def cleanup_student(student_id: int):
    call("DELETE", f"{COURSE_URL}/internal/members", params={"student_id": student_id})
    call("DELETE", f"{CHAT_URL}/internal/conversations", params={"user_id": student_id})
    call("DELETE", f"{QUIZ_URL}/internal/quizzes", params={"user_id": student_id})


def cleanup_teacher(teacher_id: int):
    call("DELETE", f"{DOCUMENT_URL}/internal/documents", params={"creator_id": teacher_id})
    call("DELETE", f"{QUIZ_URL}/internal/quizzes", params={"creator_id": teacher_id})
    call("DELETE", f"{CHAT_URL}/internal/conversations", params={"user_id": teacher_id})


def cleanup_admin(admin_id: int):
    call("DELETE", f"{CHAT_URL}/internal/conversations", params={"user_id": admin_id})
