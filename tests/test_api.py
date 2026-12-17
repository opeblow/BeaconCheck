import io
import json
import time
from urllib.error import HTTPError

import cv2
import jwt
import numpy as np
import pymupdf
import pytest
from fastapi.testclient import TestClient

from api.main import Settings, create_app


def png_bytes():
    image = np.full((160, 320, 3), 255, np.uint8)
    cv2.putText(image, "field book", (8, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    ok, data = cv2.imencode(".png", image)
    assert ok
    return data.tobytes()


def prediction():
    bearings = ["0d00'00\"", "90d00'00\"", "180d00'00\"", "270d00'00\""]
    legs = []
    for i, bearing in enumerate(bearings):
        legs.append(
            {
                "bearing_dms": bearing,
                "distance_m": 100.0,
                "bearing_bbox": [10, 10 + i * 20, 90, 15],
                "distance_bbox": [120, 10 + i * 20, 60, 15],
            }
        )
    return json.dumps({"legs": legs})


class MockModelClient:
    model = "scripted-test-client"

    def vision_read(self, image, *, prompt, schema):
        return prediction()


class FailingModelClient:
    model = "scripted-failure"

    def vision_read(self, image, *, prompt, schema):
        raise RuntimeError("secret-token-must-not-be-logged")


class InvalidJsonModelClient:
    model = "invalid-json-test-client"

    def vision_read(self, image, *, prompt, schema):
        return "{unclosed"


class KilledModelClient:
    model = "killed-call-test-client"

    def vision_read(self, image, *, prompt, schema):
        raise TimeoutError("simulated provider request killed mid-job")


class RateLimitedModelClient:
    model = "rate-limit-test-client"

    def vision_read(self, image, *, prompt, schema):
        raise HTTPError("https://provider.invalid", 429, "rate limited", {}, io.BytesIO())


def new_client(tmp_path, model_client=None, *, app_env="test", traverse_env="test"):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'api.sqlite'}",
        storage_root=tmp_path / "objects",
        session_secret="test-session-secret-that-is-long-enough",
        app_env=app_env,
        traverse_env=traverse_env,
    )
    app = create_app(settings, model_client=model_client)
    return TestClient(app), app


def register(client, email="one@example.com"):
    result = client.post(
        "/auth/register", json={"email": email, "password": "a-very-long-test-password"}
    )
    assert result.status_code == 201, result.text
    return result.json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def create_uploaded_job(client, token, *, mode="surveyor", job_inputs=None):
    created = client.post("/jobs", headers=auth(token), json={"mode": mode, **(job_inputs or {})})
    assert created.status_code == 201, created.text
    job = created.json()
    uploaded = client.put(
        job["upload_url"],
        content=png_bytes(),
        headers={
            "content-type": "image/png",
            "x-filename": "field.png",
            "x-upload-token": job["upload_token"],
        },
    )
    assert uploaded.status_code == 204, uploaded.text
    return created.json()["id"]


def test_auth_hashes_passwords_issues_signed_sessions_and_rate_limits_login(tmp_path):
    client, app = new_client(tmp_path)
    token = register(client)
    me = client.get("/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["email"] == "one@example.com"
    user = app.state.db.execute("SELECT password_hash FROM users")[0]["password_hash"]
    assert user.startswith("$argon2")
    for _ in range(5):
        assert (
            client.post(
                "/auth/login", json={"email": "one@example.com", "password": "bad-password-value"}
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/auth/login", json={"email": "one@example.com", "password": "bad-password-value"}
        ).status_code
        == 429
    )


def test_another_user_cannot_read_or_delete_a_job(tmp_path):
    client, _ = new_client(tmp_path)
    owner = register(client)
    stranger = register(client, "two@example.com")
    job_id = create_uploaded_job(client, owner)
    assert client.get(f"/jobs/{job_id}", headers=auth(stranger)).status_code == 404
    assert client.delete(f"/jobs/{job_id}", headers=auth(stranger)).status_code == 404
    assert client.get(f"/jobs/{job_id}", headers=auth(owner)).status_code == 200


def test_full_job_lifecycle_mock_extract_review_compute_report_export_and_delete(tmp_path):
    client, app = new_client(tmp_path, MockModelClient())
    token = register(client)
    job_id = create_uploaded_job(client, token)
    stream = client.post(f"/jobs/{job_id}/extract", headers=auth(token))
    assert stream.status_code == 200
    assert all(
        f'"stage":"{stage}"' in stream.text
        for stage in ("preprocess", "layout", "reading", "consensus")
    )
    assert '"status":"review"' in stream.text
    job = client.get(f"/jobs/{job_id}", headers=auth(token)).json()
    assert len(job["fields"]) == 8
    assert job["fields"][0]["bbox"]
    assert job["result"] is None
    assert client.post(f"/jobs/{job_id}/compute", headers=auth(token)).status_code == 409
    assert client.get("/jobs", headers=auth(token)).json()["jobs"][0]["id"] == job_id
    scan = client.get(f"/jobs/{job_id}/image", headers=auth(token))
    assert scan.status_code == 200 and scan.content.startswith(b"\x89PNG")
    for item in job["fields"]:
        value = item["consensus_value"]
        result = client.patch(
            f"/jobs/{job_id}/fields/{item['id']}",
            headers=auth(token),
            json={"value": value, "confirm": True},
        )
        assert result.status_code == 200, result.text
    computed = client.get(f"/jobs/{job_id}", headers=auth(token)).json()
    assert computed["job"]["status"] == "computed"
    assert computed["result"]["engine_version"]
    assert computed["result"]["payload"]["tolerance_denominator"] == 5000
    assert client.post(f"/jobs/{job_id}/compute", headers=auth(token)).status_code == 200
    correction = client.post(
        f"/jobs/{job_id}/corrections",
        headers=auth(token),
        json={"leg_index": 0, "correction_type": "distance"},
    )
    assert correction.status_code == 200, correction.text
    assert correction.json()["result"]["engine_version"]
    assert (
        client.get(f"/jobs/{job_id}/export.csv", headers=auth(token))
        .headers["content-type"]
        .startswith("text/csv")
    )
    csv_export = client.get(f"/jobs/{job_id}/export.csv", headers=auth(token))
    assert "beaconcheck-" in csv_export.headers["content-disposition"]
    csv_import = client.post(
        f"/jobs/{job_id}/import.csv",
        headers={**auth(token), "content-type": "text/csv"},
        content=csv_export.content,
    )
    assert csv_import.status_code == 200 and csv_import.json()["exact_match"] is True
    current_points = client.get(f"/jobs/{job_id}", headers=auth(token)).json()["result"]["payload"][
        "adjusted_points_ne_m"
    ]
    expected_points = current_points
    assert [[row[1], row[2]] for row in csv_import.json()["coordinates"]] == expected_points
    report = client.post(f"/jobs/{job_id}/report", headers=auth(token))
    assert report.status_code == 200 and report.content.startswith(b"%PDF")
    assert "beaconcheck-" in report.headers["content-disposition"]
    pdf = pymupdf.open(stream=report.content, filetype="pdf")
    pages_text = [page.get_text() for page in pdf]
    assert pages_text[0].startswith("Limits and intended use")
    assert "BeaconCheck cannot confirm" in pages_text[0]
    assert "registration, ownership, overlaps, or authenticity" in pages_text[0]
    assert "1:5000" in "\n".join(pages_text)
    assert "PRD Section 6 configurable default" in "\n".join(pages_text)
    assert "Northing misclosure" in "\n".join(pages_text)
    assert "Bowditch correction" in "\n".join(pages_text)
    assert "Confirmed survey inputs" in "\n".join(pages_text)
    assert any("Source image" in text for text in pages_text)
    assert any(page.get_images() for page in pdf)
    for page_index, page in enumerate(pdf, 1):
        image_path = tmp_path / f"report-page-{page_index}.png"
        page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25), alpha=False).save(image_path)
        assert image_path.stat().st_size > 10_000
    computation = client.get(f"/jobs/{job_id}/computation.pdf", headers=auth(token))
    assert computation.status_code == 200 and computation.content.startswith(b"%PDF")
    computation_pages = pymupdf.open(stream=computation.content, filetype="pdf")
    assert "Computed values, formulas, and inputs" in "\n".join(
        p.get_text() for p in computation_pages
    )
    for page_index, page in enumerate(computation_pages, 1):
        image_path = tmp_path / f"computation-page-{page_index}.png"
        page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25), alpha=False).save(image_path)
        assert image_path.stat().st_size > 10_000
    assert (
        app.state.db.execute("SELECT COUNT(*) AS n FROM reports WHERE job_id=?", (job_id,))[0]["n"]
        == 1
    )
    key = app.state.db.execute("SELECT storage_key FROM documents WHERE job_id=?", (job_id,))[0][
        "storage_key"
    ]
    processed_key = app.state.db.execute(
        "SELECT processed_key FROM documents WHERE job_id=?", (job_id,)
    )[0]["processed_key"]
    assert app.state.storage.get(key)
    assert processed_key and app.state.storage.get(processed_key)
    assert client.delete(f"/jobs/{job_id}", headers=auth(token)).status_code == 204
    for table in (
        "jobs",
        "documents",
        "extraction_passes",
        "fields",
        "legs",
        "results",
        "findings",
        "reports",
    ):
        column = "id" if table == "jobs" else "job_id"
        assert (
            app.state.db.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE {column}=?", (job_id,))[
                0
            ]["n"]
            == 0
        )
    assert not (tmp_path / "objects" / key).exists()
    assert not (tmp_path / "objects" / processed_key).exists()


def test_model_failure_mid_job_fails_explicitly_and_does_not_log_secrets(tmp_path):
    client, app = new_client(tmp_path, FailingModelClient())
    token = register(client)
    job_id = create_uploaded_job(client, token)
    stream = client.post(f"/jobs/{job_id}/extract", headers=auth(token))
    assert "event: error" in stream.text
    assert "No values were accepted" in stream.text
    assert "secret-token-must-not-be-logged" not in stream.text
    job = client.get(f"/jobs/{job_id}", headers=auth(token)).json()["job"]
    assert job["status"] == "failed"
    assert "secret-token-must-not-be-logged" not in str(
        app.state.db.execute(
            "SELECT raw_json,params FROM extraction_passes WHERE job_id=?", (job_id,)
        )
    )


def test_missing_production_api_key_health_is_unavailable_and_extraction_is_specific(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'test.sqlite'}",
        storage_root=tmp_path / "obj",
        session_secret="test-session-secret-that-is-long-enough",
        app_env="test",
        traverse_env="test",
    )
    client = TestClient(create_app(settings))
    health = client.get("/health").json()
    assert health["model_access"] == "unavailable"
    assert health["model_access_reason"] == "FIREWORKS_API_KEY is not configured."
    token = register(client)
    job_id = client.post("/jobs", headers=auth(token), json={}).json()["id"]
    response = client.post(f"/jobs/{job_id}/extract", headers=auth(token))
    assert response.status_code == 503
    assert "FIREWORKS_API_KEY is not configured" in response.json()["detail"]


def test_production_refuses_development_fixture_flag(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'unused.sqlite'}",
        storage_root=tmp_path / "obj",
        session_secret="test-session-secret-that-is-long-enough",
        app_env="production",
        traverse_env="development",
    )
    with pytest.raises(RuntimeError, match="Production refuses development fixture mode"):
        create_app(settings)


def test_signed_upload_link_cannot_be_used_for_a_different_job(tmp_path):
    client, _ = new_client(tmp_path)
    token = register(client)
    job_id = client.post("/jobs", headers=auth(token), json={}).json()["id"]
    signed = client.post("/jobs", headers=auth(token), json={}).json()["upload_token"]
    response = client.put(
        f"/uploads/{job_id}",
        content=png_bytes(),
        headers={"content-type": "image/png", "x-filename": "scan.png", "x-upload-token": signed},
    )
    assert response.status_code == 403


def test_account_deletion_removes_user_jobs_and_private_images(tmp_path):
    client, app = new_client(tmp_path, MockModelClient())
    token = register(client)
    job_id = create_uploaded_job(client, token)
    key = app.state.db.execute("SELECT storage_key FROM documents WHERE job_id=?", (job_id,))[0][
        "storage_key"
    ]
    assert client.delete("/account", headers=auth(token)).status_code == 204
    assert app.state.db.execute("SELECT COUNT(*) AS n FROM users")[0]["n"] == 0
    assert app.state.db.execute("SELECT COUNT(*) AS n FROM jobs")[0]["n"] == 0
    assert not (tmp_path / "objects" / key).exists()


def test_verify_mode_records_area_internal_and_coordinate_findings(tmp_path):
    from pyproj import Transformer

    forward = Transformer.from_crs(4326, 26392, always_xy=True)
    easting, northing = forward.transform(7.5, 9.0)
    client, _ = new_client(tmp_path, MockModelClient())
    token = register(client)
    job_id = create_uploaded_job(
        client,
        token,
        mode="verify",
        job_inputs={
            "stated_area_m2": 9_000,
            "coordinate_system_epsg": 26392,
            "start_easting_m": easting,
            "start_northing_m": northing,
        },
    )
    stream = client.post(f"/jobs/{job_id}/extract", headers=auth(token))
    assert "event: complete" in stream.text
    job = client.get(f"/jobs/{job_id}", headers=auth(token)).json()
    for field in job["fields"]:
        result = client.patch(
            f"/jobs/{job_id}/fields/{field['id']}",
            headers=auth(token),
            json={"value": field["consensus_value"], "confirm": True},
        )
        assert result.status_code == 200
    findings = {
        item["kind"]: item
        for item in client.get(f"/jobs/{job_id}", headers=auth(token)).json()["findings"]
    }
    assert {
        "verify_internal_consistency",
        "verify_stated_area",
        "verify_coordinate_system",
    } <= findings.keys()
    assert "inconsistent with" in findings["verify_stated_area"]["message"]
    assert "could not confirm" not in findings["verify_coordinate_system"]["message"]
    assert "could not confirm" in findings["verify_coordinate_system"]["message"].lower()
    assert findings["verify_coordinate_system"]["severity"] == "pass"
    assert (
        findings["closure"]["evidence"]["source"]
        == "PRD Section 6 configurable default; not a legal-compliance claim"
    )
    assert all(
        "inconsistent with" in item["message"].lower()
        or "could not confirm" in item["message"].lower()
        for item in findings.values()
        if item["kind"].startswith("verify_") or item["kind"] == "closure"
    )


def test_pdf_generation_refuses_missing_limits_statement(tmp_path, monkeypatch):
    import api.main as api_main

    client, _ = new_client(tmp_path, MockModelClient())
    token = register(client)
    job_id = create_uploaded_job(client, token)
    client.post(f"/jobs/{job_id}/extract", headers=auth(token))
    for field in client.get(f"/jobs/{job_id}", headers=auth(token)).json()["fields"]:
        client.patch(
            f"/jobs/{job_id}/fields/{field['id']}",
            headers=auth(token),
            json={"value": field["consensus_value"], "confirm": True},
        )
    monkeypatch.setattr(api_main, "LIMITS_STATEMENT", " ")
    report = client.post(f"/jobs/{job_id}/report", headers=auth(token))
    assert report.status_code == 500
    assert "required limits statement is missing" in report.json()["detail"]


@pytest.mark.parametrize(
    ("model", "expected_status", "expected_phrase"),
    [
        (KilledModelClient(), "failed", "Model call timed out"),
        (RateLimitedModelClient(), "failed", "rate limit persisted"),
        (InvalidJsonModelClient(), "review", "event: complete"),
    ],
    ids=["model-call-killed", "provider-rate-limit", "invalid-json"],
)
def test_extraction_provider_failures_are_explicit_and_never_accepted(
    tmp_path, model, expected_status, expected_phrase
):
    client, _ = new_client(tmp_path, model)
    token = register(client)
    job_id = create_uploaded_job(client, token)
    response = client.post(f"/jobs/{job_id}/extract", headers=auth(token))
    assert expected_phrase in response.text
    result = client.get(f"/jobs/{job_id}", headers=auth(token)).json()
    assert result["job"]["status"] == expected_status
    if expected_status == "review":
        assert result["result"] is None
        assert all(
            field["uncertain"] and field["consensus_value"] is None for field in result["fields"]
        )


def test_corrupt_and_oversized_uploads_are_rejected(tmp_path):
    client, _ = new_client(tmp_path)
    token = register(client)
    created = client.post("/jobs", headers=auth(token), json={}).json()
    headers = {
        "content-type": "image/png",
        "x-filename": "scan.png",
        "x-upload-token": created["upload_token"],
    }
    corrupt = client.put(created["upload_url"], content=b"not a png", headers=headers)
    assert corrupt.status_code == 422 and "readable image" in corrupt.json()["detail"]
    oversized = client.put(
        created["upload_url"], content=bytes(20 * 1024 * 1024 + 1), headers=headers
    )
    assert oversized.status_code == 422 and "20 MiB" in oversized.json()["detail"]


def test_expired_session_is_rejected(tmp_path):
    client, app = new_client(tmp_path)
    register(client)
    user_id = app.state.db.execute("SELECT id FROM users")[0]["id"]
    expired = jwt.encode(
        {"sub": user_id, "iat": int(time.time()) - 120, "exp": int(time.time()) - 60},
        app.state.settings.session_secret,
        algorithm="HS256",
    )
    assert client.get("/auth/me", headers=auth(expired)).status_code == 401
    assert client.get("/jobs", headers=auth(expired)).status_code == 401
