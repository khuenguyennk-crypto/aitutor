import os

from http_client import call

AUTH_URL = os.getenv("AUTH_URL", "http://auth-service:8000")
DOCUMENT_URL = os.getenv("DOCUMENT_URL", "http://document-service:8000")
CHAT_URL = os.getenv("CHAT_URL", "http://chat-service:8000")
QUIZ_URL = os.getenv("QUIZ_URL", "http://quiz-service:8000")
EXAM_URL = os.getenv("EXAM_URL", "http://exam-service:8000")


def users_by_ids(ids) -> dict:
    unique = set()
    for i in ids:
        if i:
            unique.add(int(i))
    ids = sorted(unique)
    if not ids:
        return {}
    data = call("GET", f"{AUTH_URL}/internal/users", params={"ids": ",".join(map(str, ids))})
    result = {}
    for u in data:
        result[u["user_id"]] = u
    return result


def users_by_codes(codes: list) -> list:
    return call("POST", f"{AUTH_URL}/internal/users/by-codes", json={"student_codes": codes})


def users_by_emails(emails: list) -> list:
    return call("POST", f"{AUTH_URL}/internal/users/by-emails", json={"emails": emails})


def cleanup_course(course_id: int):
    params = {"course_id": course_id}
    call("DELETE", f"{DOCUMENT_URL}/internal/documents", params=params)
    call("DELETE", f"{CHAT_URL}/internal/conversations", params=params)
    call("DELETE", f"{QUIZ_URL}/internal/quizzes", params=params)
    call("DELETE", f"{EXAM_URL}/internal/sessions", params=params)


def cleanup_class(class_id: int):
    params = {"class_id": class_id}
    call("DELETE", f"{DOCUMENT_URL}/internal/documents", params=params)
    call("DELETE", f"{QUIZ_URL}/internal/quizzes", params=params)
    call("DELETE", f"{EXAM_URL}/internal/sessions", params=params)
