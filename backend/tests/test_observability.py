import json
import logging
import uuid

from app.observability import JsonLogFormatter, resolve_request_id


def test_valid_request_id_is_preserved_for_log_correlation():
    assert resolve_request_id("test-run-42") == "test-run-42"


def test_missing_request_id_is_generated_as_uuid():
    assert uuid.UUID(resolve_request_id(None))


def test_unsafe_request_id_is_replaced():
    resolved = resolve_request_id("../../sensitive?value")
    assert resolved != "../../sensitive?value"
    assert uuid.UUID(resolved)


def test_structured_log_includes_request_and_http_fields_without_headers_or_body():
    record = logging.LogRecord("inspectiq.test", logging.INFO, "", 0, "request_completed", (), None)
    record.http_method = "POST"
    record.http_route = "/api/classify"
    record.http_status = 429
    record.duration_ms = 31.4
    payload = json.loads(JsonLogFormatter().format(record))

    assert payload["message"] == "request_completed"
    assert payload["http_method"] == "POST"
    assert payload["http_route"] == "/api/classify"
    assert payload["http_status"] == 429
    assert payload["duration_ms"] == 31.4
    assert "headers" not in payload
    assert "body" not in payload


def test_health_response_echoes_valid_request_id():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        response = client.get("/api/health", headers={"X-Request-ID": "poc-test-17"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "poc-test-17"


def test_prometheus_metrics_endpoint_is_exposed():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        response = client.get("/metrics")

    assert response.status_code == 200
    assert "inspectiq_ai_endpoint_requests_total" in response.text
    assert "inspectiq_ai_model_calls_total" in response.text
    assert "inspectiq_ai_model_call_duration_seconds" in response.text
    assert "inspectiq_ai_classification_confidence" in response.text
    assert "python_gc_" not in response.text
    assert "process_" not in response.text
