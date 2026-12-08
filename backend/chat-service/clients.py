import json
import os

import httpx

from http_client import INTERNAL_KEY, call

COURSE_URL = os.getenv("COURSE_URL", "http://course-service:8000")
DOCUMENT_URL = os.getenv("DOCUMENT_URL", "http://document-service:8000")
EXAM_URL = os.getenv("EXAM_URL", "http://exam-service:8000")
QUIZ_URL = os.getenv("QUIZ_URL", "http://quiz-service:8000")


def access(user_id: int, role: str, course_id: int) -> dict:
    return call("GET", f"{COURSE_URL}/internal/access", params={"user_id": user_id, "role": role, "course_id": course_id})


def courses_info(ids) -> dict:
    unique = set()
    for i in ids:
        unique.add(int(i))
    ids = sorted(unique)
    if not ids:
        return {}
    rows = call("GET", f"{COURSE_URL}/internal/courses", params={"ids": ",".join(map(str, ids))})
    result = {}
    for r in rows:
        result[r["course_id"]] = r
    return result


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


def search(course_id: int, class_ids: list, query: str, original: str, k: int = 8) -> dict:
    body = {"course_id": course_id, "class_ids": class_ids, "query": query, "original": original, "k": k}
    return call("POST", f"{DOCUMENT_URL}/internal/search", json=body, timeout=60.0)


def chunks_by_page(course_id: int, class_ids: list, page_scope: str, limit: int = 8) -> dict:
    params = {"course_id": course_id, "class_ids": ",".join(map(str, class_ids)), "scope": page_scope,
              "match": "any", "limit": limit}
    return call("GET", f"{DOCUMENT_URL}/internal/chunks", params=params)


def exam_sessions(class_ids: list, period_type: str = None) -> list:
    params = {"class_ids": ",".join(map(str, class_ids))}
    if period_type:
        params["period_type"] = period_type
    return call("GET", f"{EXAM_URL}/internal/sessions", params=params)


def practice_quiz_stream(body: dict):
    with httpx.stream("POST", f"{QUIZ_URL}/internal/quizzes/practice", json=body,
                      headers={"X-Internal-Key": INTERNAL_KEY}, timeout=300.0) as response:
        if response.status_code >= 400:
            yield "error", {"message": "Không tạo được quiz, vui lòng thử lại sau"}
            return
        event = "message"
        for line in response.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                yield event, json.loads(line[5:].strip())
