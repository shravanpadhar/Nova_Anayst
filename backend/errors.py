"""NovaError + error codes. API errors are always {"error": {code, message, hint, request_id}}."""
from __future__ import annotations

STATUS = {
    "POLICY_VIOLATION": 400, "SQL_ERROR": 400, "SQL_TIMEOUT": 408, "ROW_LIMIT": 400,
    "DATASET_NOT_FOUND": 404, "DATASET_EXPIRED": 410, "UPLOAD_INVALID": 400, "UPLOAD_TOO_LARGE": 413,
    "QUOTA_EXCEEDED": 429, "LLM_RATE_LIMITED": 429, "LLM_ALL_PROVIDERS_FAILED": 503, "LLM_BAD_OUTPUT": 502,
    "RUN_STEP_CAP": 400, "DB_UNAVAILABLE": 503, "NOT_FOUND": 404, "FORBIDDEN": 403, "INTERNAL": 500,
}

HINTS = {
    "LLM_ALL_PROVIDERS_FAILED": "All free AI quotas are used up right now. Try a cached demo question, add your own "
    "free Gemini key in Settings, or come back later.",
    "QUOTA_EXCEEDED": "Daily limits reset at midnight UTC. Adding your own Gemini key in Settings raises your limit.",
    "SQL_TIMEOUT": "Try aggregating more or filtering to fewer rows.",
    "POLICY_VIOLATION": "That column is restricted by the dataset's governance policy.",
    "DATASET_EXPIRED": "Uploads are deleted after 24 hours. Upload the file again.",
}


class NovaError(Exception):
    def __init__(self, code: str, message: str, hint: str | None = None, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint if hint is not None else HINTS.get(code, "")
        self.status = status or STATUS.get(code, 500)

    def to_dict(self, request_id: str = "") -> dict:
        return {"error": {"code": self.code, "message": self.message, "hint": self.hint, "request_id": request_id}}
