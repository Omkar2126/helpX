"""Health, docs, metrics and error-envelope basics."""

from __future__ import annotations

from tests.conftest import API


def test_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "helpx-api"
    assert body["environment"] == "test"
    assert response.headers.get("x-request-id")


def test_readiness_checks_database(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_metrics_endpoint(client):
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "helpx_http_requests_total" in response.text


def test_openapi_available_in_non_production(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/requests" in paths
    assert "/api/v1/volunteer/tasks/{assignment_id}/finish" in paths


def test_unknown_route_returns_error_envelope(client):
    response = client.get(f"{API}/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["request_id"]
    assert "detail" not in body


def test_validation_errors_use_envelope(client):
    response = client.post(f"{API}/auth/dev/token", json={"uid": "x"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["errors"][0]["field"] == "uid"


def test_security_headers_present(client):
    response = client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_request_id_is_echoed(client):
    response = client.get("/health", headers={"X-Request-ID": "test-req-id-123"})
    assert response.headers["x-request-id"] == "test-req-id-123"


def test_oversized_json_body_rejected(client):
    huge = "x" * (1_048_576 + 200)
    response = client.post(
        f"{API}/auth/dev/token", json={"uid": "user-1", "phone_number": huge}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
