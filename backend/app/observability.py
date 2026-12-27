from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re
import uuid

from prometheus_client import CollectorRegistry, Counter, Histogram

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
request_id_context: ContextVar[str] = ContextVar("inspectiq_request_id", default="-")

AI_REGISTRY = CollectorRegistry(auto_describe=True)
AI_ENDPOINT_REQUESTS = Counter(
    "inspectiq_ai_endpoint_requests_total",
    "AI classification endpoint requests by HTTP status",
    ("status",),
    registry=AI_REGISTRY,
)
AI_MODEL_CALLS = Counter(
    "inspectiq_ai_model_calls_total",
    "AI model calls by outcome and configured model",
    ("outcome", "model"),
    registry=AI_REGISTRY,
)
AI_MODEL_CALL_DURATION = Histogram(
    "inspectiq_ai_model_call_duration_seconds",
    "AI model call duration in seconds",
    ("model",),
    registry=AI_REGISTRY,
)
AI_CONFIDENCE = Histogram(
    "inspectiq_ai_classification_confidence",
    "Confidence returned by successful AI classifications",
    ("model",),
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
    registry=AI_REGISTRY,
)


def resolve_request_id(candidate: str | None) -> str:
    """Accept a short safe correlation ID or create a fresh UUID."""
    if candidate and _REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate
    return str(uuid.uuid4())


class JsonLogFormatter(logging.Formatter):
    """Emit one JSON object per log event without request bodies or headers."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_context.get(),
        }
        for field in ("http_method", "http_route", "http_status", "duration_ms"):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


logger = logging.getLogger("inspectiq")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False
