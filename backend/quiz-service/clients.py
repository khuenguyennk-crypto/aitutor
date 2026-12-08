import os

from http_client import call

AUTH_URL = os.getenv("AUTH_URL", "http://auth-service:8000")
COURSE_URL = os.getenv("COURSE_URL", "http://course-service:8000")
DOCUMENT_URL = os.getenv("DOCUMENT_URL", "http://document-service:8000")


def access(user_id: int, role: str, course_id: int) -> dict:
    return call("GET", f"{COURSE_URL}/internal/access", params={"user_id": user_id, "role": role, "course_id": course_id})


def user_classes(user) -> dict:
    return call("GET", f"{COURSE_URL}/internal/user-classes", params={"user_id": user.id, "role": user.role})


def classes_info(class_ids) -> dict:
    unique = set()
    for i in class_ids:
        unique.add(int(i))
    ids = sorted(unique)
    if not ids:
        return {}
    rows = call("POST", f"{COURSE_URL}/internal/classes/check", json={"class_ids": ids})
    result = {}
    for r in rows:
        result[r["class_id"]] = r
    return result


def class_students(class_id: int) -> list:
    return call("GET", f"{COURSE_URL}/internal/classes/{class_id}/students")


def users_by_ids(ids) -> dict:
    unique = set()
    for i in ids:
        unique.add(int(i))
    ids = sorted(unique)
    if not ids:
        return {}
    rows = call("GET", f"{AUTH_URL}/internal/users", params={"ids": ",".join(map(str, ids))})
    result = {}
    for u in rows:
        result[u["user_id"]] = u
    return result


def chunks_by_scope(course_id: int, class_ids: list, scope: str, match: str, limit: int = 15) -> dict:
    params = {"course_id": course_id, "class_ids": ",".join(map(str, class_ids)), "scope": scope, "match": match, "limit": limit}
    return call("GET", f"{DOCUMENT_URL}/internal/chunks", params=params)


def search_scope(course_id: int, class_ids: list, scope: str, match: str, k: int = 15) -> dict:
    body = {"course_id": course_id, "class_ids": class_ids, "query": scope, "k": k}
    return call("POST", f"{DOCUMENT_URL}/internal/search-scope", json=body, params={"match": match}, timeout=60.0)
