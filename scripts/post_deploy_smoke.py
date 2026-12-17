"""Run a real API smoke lifecycle using a labeled synthetic page."""

from __future__ import annotations

import json
import os
import secrets
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def request(base: str, path: str, *, method: str = "GET", body: Any = None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        base.rstrip("/") + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            raw = response.read()
            content_type = response.headers.get("content-type", "")
            return response.status, json.loads(raw) if "json" in content_type else raw
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} {path} returned HTTP {exc.code}: {body_text[:300]}") from None


def main() -> int:
    base = os.getenv("BEACONCHECK_API_URL", os.getenv("TRAVERSE_API_URL", "")).rstrip("/")
    if not base:
        print("FAIL: set BEACONCHECK_API_URL to the deployed API base URL.")
        return 2
    image_path = ROOT / "eval" / "samples" / "synthetic_square_wcb_clean.png"
    truth_path = ROOT / "eval" / "truth" / "synthetic_square_wcb_clean.json"
    if not image_path.is_file() or not truth_path.is_file():
        print("FAIL: the labeled synthetic smoke page is missing from eval/samples or eval/truth.")
        return 2
    token = None
    job_id = None
    user_created = False
    email = f"beaconcheck-smoke-{uuid.uuid4().hex[:12]}@example.com"
    password = secrets.token_urlsafe(32)
    user_headers = lambda: {"Authorization": f"Bearer {token}"}
    try:
        _, health = request(base, "/health")
        if health.get("development_fixture_active"):
            raise RuntimeError(
                "API reports development fixture mode; smoke test refuses fake extraction."
            )
        _, registration = request(
            base,
            "/auth/register",
            method="POST",
            body={"email": email, "password": password},
        )
        token = registration["token"]
        user_created = True
        _, job = request(
            base, "/jobs", method="POST", body={"mode": "surveyor"}, headers=user_headers()
        )
        job_id = job["id"]
        upload = urllib.request.Request(
            base + job["upload_url"],
            data=image_path.read_bytes(),
            method="PUT",
            headers={
                "Authorization": f"Bearer {token}",
                "X-Upload-Token": job["upload_token"],
                "X-Filename": image_path.name,
                "Content-Type": "image/png",
            },
        )
        with urllib.request.urlopen(upload, timeout=60) as response:
            if response.status != 204:
                raise RuntimeError(f"Image upload returned HTTP {response.status}.")
        _, events = request(base, f"/jobs/{job_id}/extract", method="POST", headers=user_headers())
        event_text = events.decode("utf-8", "replace")
        if "event: error" in event_text or '"status":"review"' not in event_text:
            raise RuntimeError(
                "Extraction did not complete successfully on the real configured model."
            )
        truth = json.loads(truth_path.read_text(encoding="utf-8-sig"))
        _, review = request(base, f"/jobs/{job_id}", headers=user_headers())
        fields = {field["path"]: field for field in review["fields"]}
        for index, expected in enumerate(truth["legs"]):
            for name in ("bearing_dms", "distance_m"):
                path = f"legs.{index}.{name}"
                field = fields.get(path)
                if (
                    not field
                    or field["uncertain"]
                    or field["consensus_value"] is None
                    or not field["bbox"]
                ):
                    raise RuntimeError(
                        f"Smoke extraction left {path} uncertain or without a source box."
                    )
                actual = field["consensus_value"]
                matches = (
                    actual == expected[name]
                    if name == "bearing_dms"
                    else abs(float(actual) - float(expected[name])) <= 0.001
                )
                if not matches:
                    raise RuntimeError(
                        f"Synthetic ground-truth check failed for {path}; no values were confirmed."
                    )
                status, _ = request(
                    base,
                    f"/jobs/{job_id}/fields/{field['id']}",
                    method="PATCH",
                    body={"value": actual, "confirm": True},
                    headers=user_headers(),
                )
                if status != 200:
                    raise RuntimeError(f"Could not confirm verified synthetic field {path}.")
        _, result = request(base, f"/jobs/{job_id}/compute", method="POST", headers=user_headers())
        if not result.get("result", {}).get("engine_version"):
            raise RuntimeError("Compute response is missing the engine version.")
        _, saved = request(base, f"/jobs/{job_id}", headers=user_headers())
        if not saved.get("result") or saved["job"]["status"] != "computed":
            raise RuntimeError("The job did not reach computed status.")
        print(
            f"PASS: signup, synthetic upload, real extraction, ground-truth check, and compute ({saved['result']['engine_version']})."
        )
        return 0
    except Exception as exc:  # noqa: BLE001 - produce a concise failure for any smoke assertion
        print(f"FAIL: {type(exc).__name__}: {exc}")
        return 1
    finally:
        if token and job_id:
            try:
                request(base, f"/jobs/{job_id}", method="DELETE", headers=user_headers())
            except Exception:  # noqa: BLE001 - cleanup is best effort after reporting job failure
                print("WARN: temporary job cleanup did not complete; delete it from the API.")
        if token and user_created:
            try:
                request(base, "/account", method="DELETE", headers=user_headers())
            except Exception:  # noqa: BLE001 - cleanup is best effort after reporting job failure
                print("WARN: temporary account cleanup did not complete; delete it from the API.")


if __name__ == "__main__":
    sys.exit(main())
