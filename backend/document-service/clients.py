import os

from http_client import call

COURSE_URL = os.getenv("COURSE_URL", "http://course-service:8000")


def access(user, course_id: int) -> dict:
    return call("GET", f"{COURSE_URL}/internal/access", params={"user_id": user.id, "role": user.role, "course_id": course_id})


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
