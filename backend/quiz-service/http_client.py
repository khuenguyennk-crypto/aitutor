import os

import httpx

from security import fail

INTERNAL_KEY = os.getenv("INTERNAL_KEY", "dev-internal-key")

_client = httpx.Client(headers={"X-Internal-Key": INTERNAL_KEY}, timeout=15.0)


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


def call(method: str, url: str, *, json=None, params=None, timeout: float = 15.0):
    try:
        response = _client.request(method, url, json=json, params=params, timeout=timeout)
    except httpx.HTTPError:
        raise ServiceError(503, "SERVICE_UNAVAILABLE", "Dịch vụ nội bộ không phản hồi, vui lòng thử lại sau")
    if response.status_code >= 400:
        code, message = "SERVICE_ERROR", "Lỗi từ dịch vụ nội bộ"
        try:
            err = response.json().get("error", {})
            code = err.get("code", code)
            message = err.get("message", message)
        except ValueError:
            pass
        raise ServiceError(response.status_code, code, message)
    if not response.content:
        return None
    return response.json()


def raise_service_error(exc: ServiceError):
    status = exc.status if exc.status < 500 else 503
    fail(status, exc.code, exc.message)
