import os
from urllib.parse import quote

import httpx
import jwt
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
INTERNAL_KEY = os.getenv("INTERNAL_KEY", "dev-internal-key")

AUTH_URL = os.getenv("AUTH_URL", "http://auth-service:8000")
COURSE_URL = os.getenv("COURSE_URL", "http://course-service:8000")
DOCUMENT_URL = os.getenv("DOCUMENT_URL", "http://document-service:8000")
CHAT_URL = os.getenv("CHAT_URL", "http://chat-service:8000")
QUIZ_URL = os.getenv("QUIZ_URL", "http://quiz-service:8000")
EXAM_URL = os.getenv("EXAM_URL", "http://exam-service:8000")

ROUTES = [
    ("/api/auth/", AUTH_URL),
    ("/api/users/", AUTH_URL),
    ("/api/courses/", COURSE_URL),
    ("/api/classes/", COURSE_URL),
    ("/api/member-requests/", COURSE_URL),
    ("/api/documents/", DOCUMENT_URL),
    ("/api/chat/", CHAT_URL),
    ("/api/quizzes/", QUIZ_URL),
    ("/api/quiz-attempts/", QUIZ_URL),
    ("/api/exams/", EXAM_URL),
]

PUBLIC_PATHS = {"/api/auth/google/", "/api/auth/token/refresh/"}

SKIP_REQUEST_HEADERS = {"host", "content-length", "connection", "x-user-id", "x-user-role", "x-user-name", "x-internal-key"}
SKIP_RESPONSE_HEADERS = {"content-length", "connection", "transfer-encoding"}

client = httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=5.0))

app = FastAPI(title="API Gateway")


def error(status: int, code: str, message: str):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def find_service(path: str):
    for prefix, url in ROUTES:
        if path.startswith(prefix):
            return url
    return None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/health")
async def health_all():
    result = {"gateway": "ok"}
    names = {"auth": AUTH_URL, "course": COURSE_URL, "document": DOCUMENT_URL,
             "chat": CHAT_URL, "quiz": QUIZ_URL, "exam": EXAM_URL}
    for name, url in names.items():
        try:
            r = await client.get(f"{url}/health", timeout=3.0)
            result[name] = "ok" if r.status_code == 200 else "error"
        except httpx.HTTPError:
            result[name] = "down"
    return result


@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy(full_path: str, request: Request):
    path = "/" + full_path

    if path.startswith("/internal"):
        return error(404, "NOT_FOUND", "Không tìm thấy")

    target = find_service(path)
    if target is None:
        return error(404, "NOT_FOUND", "Không tìm thấy")

    headers = {}
    for k, v in request.headers.items():
        if k.lower() not in SKIP_REQUEST_HEADERS:
            headers[k] = v
    headers["X-Internal-Key"] = INTERNAL_KEY

    if path not in PUBLIC_PATHS:
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            return error(401, "UNAUTHORIZED", "Chưa đăng nhập")
        try:
            payload = jwt.decode(auth[7:], JWT_SECRET, algorithms=["HS256"])
        except jwt.PyJWTError:
            return error(401, "INVALID_TOKEN", "Phiên đăng nhập đã hết hạn")
        if payload.get("type") != "access":
            return error(401, "INVALID_TOKEN", "Token không hợp lệ")
        headers["X-User-Id"] = str(payload["sub"])
        headers["X-User-Role"] = payload.get("role", "")
        headers["X-User-Name"] = quote(payload.get("name", ""))

    body = await request.body()
    url = f"{target}{path}"
    if request.url.query:
        url += "?" + request.url.query
    upstream = client.build_request(request.method, url, headers=headers, content=body)
    try:
        response = await client.send(upstream, stream=True)
    except httpx.HTTPError:
        return error(503, "SERVICE_UNAVAILABLE", "Dịch vụ đang tạm thời không khả dụng. Vui lòng thử lại sau.")

    out_headers = {}
    for k, v in response.headers.items():
        if k.lower() not in SKIP_RESPONSE_HEADERS:
            out_headers[k] = v
    return StreamingResponse(
        response.aiter_raw(),
        status_code=response.status_code,
        headers=out_headers,
        background=BackgroundTask(response.aclose),
    )
