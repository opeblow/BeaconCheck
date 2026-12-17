"""Authenticated API for private traverse jobs and reproducible engine results."""

from __future__ import annotations

import json
import math
import os
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError

import jwt
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field

from api.database import Database, configured_database_url
from api.storage import LocalObjectStorage, ObjectStorage, S3ObjectStorage
from engine.coordinate_csv import export_coordinates, import_coordinates
from engine.extraction import extract_traverse
from engine.geodesy import (
    ENGINE_VERSION,
    Leg,
    check_coordinate_plausibility,
    compute_traverse,
    leg_components,
    parse_bearing,
    rank_blunder_candidates,
)
from engine.model_client import FireworksModelClient, ModelClient, read_env_file

LIMITS_STATEMENT = (
    "BeaconCheck cannot confirm registration, ownership, overlaps, or authenticity. "
    "A country-boundary plausibility check is not a cadastral check. "
    "Consult the State Surveyor-General's office for charting and registration."
)
_passwords = PasswordHash.recommended()
_login_attempts: dict[str, list[float]] = {}
_login_lock = threading.Lock()


class DevelopmentFixtureClient:
    """Local-only sample response. Its use is surfaced by the persistent UI banner."""

    model = "development-fixture"

    def vision_read(self, image: bytes, *, prompt: str, schema: dict) -> str:
        bearings = ["0d00'00\"", "90d00'00\"", "180d00'00\"", "270d00'00\""]
        legs = [
            {
                "bearing_dms": bearing,
                "distance_m": 100.0,
                "bearing_bbox": [24, 54 + index * 32, 96, 22],
                "distance_bbox": [174, 54 + index * 32, 64, 22],
            }
            for index, bearing in enumerate(bearings)
        ]
        return json.dumps({"legs": legs})


def now() -> str:
    return datetime.now(UTC).isoformat()


def decode_json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def render_pdf(
    job_id: str,
    job: dict[str, Any],
    payload: dict[str, Any],
    db: Database,
    storage: ObjectStorage,
    *,
    computation_sheet: bool,
) -> bytes:
    if not LIMITS_STATEMENT.strip():
        raise HTTPException(
            500, "The required limits statement is missing; PDF generation was refused."
        )
    from api.reporting import build_pdf

    fields = db.execute(
        "SELECT path,consensus_value,bbox,confirmed_by_user FROM fields WHERE job_id=? ORDER BY path",
        (job_id,),
    )
    for field in fields:
        field["consensus_value"] = (
            json.loads(field["consensus_value"]) if field["consensus_value"] else None
        )
        field["bbox"] = decode_json(field["bbox"]) if field["bbox"] else None
    findings = db.execute("SELECT kind,severity,message FROM findings WHERE job_id=?", (job_id,))
    legs = db.execute("SELECT bearing,distance FROM legs WHERE job_id=? ORDER BY seq", (job_id,))
    docs = db.execute("SELECT storage_key FROM documents WHERE job_id=?", (job_id,))
    scan = storage.get(docs[0]["storage_key"]) if docs else b""
    try:
        return build_pdf(
            job_id=job_id,
            mode=job["mode"],
            payload=payload,
            tolerance_source=job["tolerance_source"],
            fields=fields,
            legs=legs,
            findings=findings,
            source_image=scan,
            limits_statement=LIMITS_STATEMENT,
            computation_sheet=computation_sheet,
        )
    except ValueError as exc:
        raise HTTPException(500, str(exc)) from exc


class Settings(BaseModel):
    database_url: str
    storage_root: Path = Path(".local-objects")
    session_secret: str
    app_env: str = "production"
    traverse_env: str = "production"
    fireworks_api_key: str | None = None
    fireworks_model: str | None = None


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)


class CreateJob(BaseModel):
    mode: str = "surveyor"
    tolerance: int = 5000
    tolerance_source: str = "PRD Section 6 configurable default; not a legal-compliance claim"
    stated_area_m2: float | None = Field(default=None, gt=0)
    coordinate_system_epsg: int | None = None
    start_easting_m: float | None = None
    start_northing_m: float | None = None


class FieldUpdate(BaseModel):
    value: str | float | int
    confirm: bool = True


class Correction(BaseModel):
    leg_index: int = Field(ge=0)
    correction_type: str


def environment_settings() -> Settings:
    app_env = os.getenv("APP_ENV", "production").lower()
    traverse_env = os.getenv("BEACONCHECK_ENV", os.getenv("TRAVERSE_ENV", "production")).lower()
    secret = os.getenv("SESSION_SECRET")
    if not secret and app_env in {"development", "test"}:
        secret = secrets.token_urlsafe(32)
    if not secret:
        raise RuntimeError("SESSION_SECRET must be configured outside development and tests.")
    if app_env == "production" and len(secret.encode("utf-8")) < 32:
        raise RuntimeError("SESSION_SECRET must contain at least 32 bytes in production.")
    return Settings(
        database_url=configured_database_url(),
        session_secret=secret,
        app_env=app_env,
        traverse_env=traverse_env,
        fireworks_api_key=os.getenv("FIREWORKS_API_KEY"),
        fireworks_model=os.getenv("FIREWORKS_MODEL"),
    )


def create_app(
    settings: Settings | None = None,
    *,
    model_client: ModelClient | None = None,
    storage: ObjectStorage | None = None,
) -> FastAPI:
    settings = settings or environment_settings()
    if settings.app_env == "production" and len(settings.session_secret.encode("utf-8")) < 32:
        raise RuntimeError("SESSION_SECRET must contain at least 32 bytes in production.")
    if settings.app_env == "production" and settings.traverse_env == "development":
        raise RuntimeError(
            "Production refuses development fixture mode (BEACONCHECK_ENV/TRAVERSE_ENV=development)."
        )
    if (
        settings.app_env == "production"
        and model_client is not None
        and not isinstance(model_client, FireworksModelClient)
    ):
        raise RuntimeError(
            "Production only permits the configured Fireworks ModelClient implementation."
        )
    if settings.traverse_env not in {"production", "development", "test"}:
        raise RuntimeError(
            "BEACONCHECK_ENV / TRAVERSE_ENV must be production, development, or test."
        )
    if settings.app_env == "production" and not settings.database_url.startswith(
        ("postgresql://", "postgres://")
    ):
        raise RuntimeError("Production requires PostgreSQL via DATABASE_URL.")
    db = Database(settings.database_url)
    db.initialize()
    if storage is None and settings.app_env == "production":
        endpoint = os.getenv("OBJECT_STORAGE_ENDPOINT")
        bucket = os.getenv("OBJECT_STORAGE_BUCKET")
        if not endpoint or not bucket:
            raise RuntimeError(
                "Production requires OBJECT_STORAGE_ENDPOINT and OBJECT_STORAGE_BUCKET."
            )
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("Production S3-compatible storage requires boto3.") from exc
        s3_client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=os.getenv("OBJECT_STORAGE_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("OBJECT_STORAGE_SECRET_ACCESS_KEY"),
        )
        objects = S3ObjectStorage(s3_client, bucket)
    else:
        objects = storage or LocalObjectStorage(settings.storage_root)
    fixture_active = settings.app_env == "development" and settings.traverse_env == "development"
    client = model_client or (
        DevelopmentFixtureClient()
        if fixture_active
        else FireworksModelClient(settings.fireworks_model or None)
    )
    app = FastAPI(title="BeaconCheck API", version="1.0.0")
    origins = (
        [os.getenv("WEB_ORIGIN", "https://beaconcheck.example.com")]
        if settings.app_env == "production"
        else ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Filename", "X-Upload-Token"],
    )
    app.state.db, app.state.storage, app.state.model_client = db, objects, client
    app.state.settings, app.state.fixture_active = settings, fixture_active

    def token_for(user_id: str) -> str:
        return jwt.encode(
            {"sub": user_id, "iat": int(time.time()), "exp": int(time.time()) + 86400},
            settings.session_secret,
            algorithm="HS256",
        )

    def current_user(authorization: str | None) -> dict[str, Any]:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Authentication required.")
        try:
            payload = jwt.decode(authorization[7:], settings.session_secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise HTTPException(401, "Session is invalid or expired.") from exc
        rows = db.execute("SELECT id,email,created_at FROM users WHERE id=?", (payload["sub"],))
        if not rows:
            raise HTTPException(401, "Session is invalid or expired.")
        return rows[0]

    def owned_job(job_id: str, user: dict[str, Any]) -> dict[str, Any]:
        try:
            uuid.UUID(job_id)
        except ValueError as exc:
            raise HTTPException(404, "Job not found.") from exc
        rows = db.execute("SELECT * FROM jobs WHERE id=? AND user_id=?", (job_id, user["id"]))
        if not rows:
            raise HTTPException(404, "Job not found.")
        return rows[0]

    def compute(job_id: str, tolerance: int) -> dict[str, Any]:
        confirmation = db.execute(
            "SELECT COUNT(*) AS total, SUM(confirmed_by_user) AS confirmed, SUM(uncertain) AS uncertain FROM fields WHERE job_id=?",
            (job_id,),
        )
        if (
            not confirmation
            or confirmation[0]["total"] < 6
            or confirmation[0]["confirmed"] != confirmation[0]["total"]
            or confirmation[0]["uncertain"]
        ):
            raise HTTPException(409, "Confirm every extracted field before computing the traverse.")
        leg_rows = db.execute("SELECT * FROM legs WHERE job_id=? ORDER BY seq", (job_id,))
        if len(leg_rows) < 3:
            raise HTTPException(
                422, "At least three confirmed legs are required to compute a traverse."
            )
        legs = [Leg(parse_bearing(row["bearing"]), row["distance"]) for row in leg_rows]
        result = compute_traverse(legs, tolerance_denominator=tolerance)
        ranking = rank_blunder_candidates(legs, tolerance_denominator=tolerance)
        raw_points = [(0.0, 0.0)]
        for leg in legs:
            north, east = leg_components(leg.bearing_deg, leg.distance_m)
            raw_points.append((raw_points[-1][0] + north, raw_points[-1][1] + east))
        payload = {
            "misclosure_n_m": result.misclosure_n_m,
            "misclosure_e_m": result.misclosure_e_m,
            "linear_misclosure_m": result.linear_misclosure_m,
            "precision_denominator": result.precision_denominator
            if result.precision_denominator != float("inf")
            else "Infinity",
            "tolerance_denominator": result.tolerance_denominator,
            "passes_tolerance": result.passes_tolerance,
            "adjusted_points_ne_m": result.adjusted_points_ne_m,
            "raw_points_ne_m": raw_points,
            "area_m2": result.area_m2,
            "total_length_m": result.total_length_m,
            "engine_version": ENGINE_VERSION,
        }
        db.execute("DELETE FROM results WHERE job_id=?", (job_id,))
        db.execute("DELETE FROM findings WHERE job_id=?", (job_id,))
        job_meta = db.execute(
            "SELECT mode,verification_inputs,tolerance_source FROM jobs WHERE id=?", (job_id,)
        )
        verify_mode = bool(job_meta and job_meta[0]["mode"] == "verify")
        tolerance_source = job_meta[0]["tolerance_source"] if job_meta else "job configuration"
        db.execute(
            "INSERT INTO results(id,job_id,misclosure_n,misclosure_e,precision_denominator,area,engine_version,payload,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                str(uuid.uuid4()),
                job_id,
                result.misclosure_n_m,
                result.misclosure_e_m,
                result.precision_denominator,
                result.area_m2,
                ENGINE_VERSION,
                db.json_value(payload),
                now(),
            ),
        )
        db.execute(
            "INSERT INTO findings(id,job_id,kind,severity,message,evidence) VALUES(?,?,?,?,?,?)",
            (
                str(uuid.uuid4()),
                job_id,
                "closure",
                "pass" if result.passes_tolerance else "fail",
                (
                    "Could not confirm an inconsistency with the configured tolerance."
                    if result.passes_tolerance
                    else "Computed precision is inconsistent with the configured tolerance."
                )
                if verify_mode
                else "Precision meets the configured tolerance."
                if result.passes_tolerance
                else "Precision does not meet the configured tolerance.",
                db.json_value(
                    {
                        "tolerance": tolerance,
                        "source": tolerance_source,
                        "misclosure_m": result.linear_misclosure_m,
                    }
                ),
            ),
        )
        if job_meta and job_meta[0]["mode"] == "verify":
            metadata = decode_json(job_meta[0]["verification_inputs"] or "{}")
            verified = db.execute(
                "SELECT path,consensus_value,confirmed_by_user,uncertain FROM fields WHERE job_id=?",
                (job_id,),
            )
            values = {field["path"]: field for field in verified}
            consistent = True
            for i, row in enumerate(leg_rows):
                for name, actual in (
                    ("bearing_dms", row["bearing"]),
                    ("distance_m", row["distance"]),
                ):
                    field = values.get(f"legs.{i}.{name}")
                    if not field or not field["confirmed_by_user"] or field["uncertain"]:
                        consistent = False
                        continue
                    given = json.loads(field["consensus_value"])
                    try:
                        matches = (
                            math.isclose(
                                parse_bearing(str(given)), parse_bearing(actual), abs_tol=1e-9
                            )
                            if name == "bearing_dms"
                            else math.isclose(float(given), float(actual), rel_tol=0, abs_tol=1e-9)
                        )
                    except (TypeError, ValueError):
                        matches = False
                    consistent = consistent and matches
            verification_findings = [
                (
                    "verify_internal_consistency",
                    "pass" if consistent else "uncertain",
                    "Could not confirm an inconsistency between confirmed fields and computed legs."
                    if consistent
                    else "Confirmed field values are inconsistent with the computed legs.",
                    {"confirmed_field_count": len(verified), "computed_leg_count": len(leg_rows)},
                )
            ]
            stated_area = metadata.get("stated_area_m2")
            area_match = (
                stated_area is not None and abs(float(stated_area) - result.area_m2) <= 0.005
            )
            verification_findings.append(
                (
                    "verify_stated_area",
                    "pass" if area_match else "uncertain" if stated_area is None else "fail",
                    "Could not confirm an inconsistency between computed area and stated area."
                    if area_match
                    else "Computed area could not confirm a comparison because no stated area was supplied."
                    if stated_area is None
                    else "Computed area is inconsistent with the stated area.",
                    {
                        "computed_area_m2": result.area_m2,
                        "stated_area_m2": stated_area,
                        "difference_m2": None
                        if stated_area is None
                        else result.area_m2 - float(stated_area),
                        "comparison_tolerance_m2": 0.005,
                        "linear_misclosure_m": result.linear_misclosure_m,
                        "precision_denominator": payload["precision_denominator"],
                    },
                )
            )
            epsg = metadata.get("coordinate_system_epsg")
            start_easting, start_northing = (
                metadata.get("start_easting_m"),
                metadata.get("start_northing_m"),
            )
            coordinate_status = None
            try:
                if epsg is None or start_easting is None or start_northing is None:
                    raise ValueError("missing reference")
                checks = [
                    check_coordinate_plausibility(start_eorthing, start_northing, int(epsg))
                    for start_eorthing, start_northing in [
                        (float(start_easting) + east, float(start_northing) + north)
                        for north, east in result.adjusted_points_ne_m
                    ]
                ]
                coordinate_status = all(
                    x.inside_nigeria and x.within_crs_area_of_use for x in checks
                )
                coordinate_message = (
                    "Could not confirm an inconsistency with Nigeria or the stated EPSG area of use."
                    if coordinate_status
                    else "Adjusted coordinates are inconsistent with Nigeria or the stated EPSG area of use."
                )
                coordinate_evidence = {
                    "epsg": epsg,
                    "checked_points": len(checks),
                    "all_inside_nigeria": all(x.inside_nigeria for x in checks),
                    "all_within_crs_area_of_use": all(x.within_crs_area_of_use for x in checks),
                }
            except (ValueError, TypeError, KeyError):
                coordinate_message = "Coordinate-system plausibility could not confirm location because valid EPSG and reference coordinates were not supplied."
                coordinate_evidence = {"epsg": epsg, "reason": "incomplete_or_invalid_reference"}
            verification_findings.append(
                (
                    "verify_coordinate_system",
                    "pass"
                    if coordinate_status
                    else "uncertain"
                    if coordinate_status is None
                    else "fail",
                    coordinate_message,
                    coordinate_evidence,
                )
            )
            for kind, severity, message, evidence in verification_findings:
                db.execute(
                    "INSERT INTO findings(id,job_id,kind,severity,message,evidence) VALUES(?,?,?,?,?,?)",
                    (str(uuid.uuid4()), job_id, kind, severity, message, db.json_value(evidence)),
                )
        for candidate in ranking.candidates[:5]:
            ev = {
                "leg_index": candidate.leg_index,
                "correction_type": candidate.correction_type,
                "residual_after_correction_m": candidate.residual_after_correction_m,
                "distance_correction_m": candidate.distance_correction_m,
                "bearing_correction_deg": candidate.bearing_correction_deg,
            }
            db.execute(
                "INSERT INTO findings(id,job_id,kind,severity,message,evidence) VALUES(?,?,?,?,?,?)",
                (
                    str(uuid.uuid4()),
                    job_id,
                    "blunder_candidate",
                    "uncertain",
                    (
                        f"Leg {candidate.leg_index + 1} is inconsistent with the assumed single-error closure model for a {candidate.correction_type} adjustment."
                        if verify_mode
                        else f"Possible {candidate.correction_type} booking slip on leg {candidate.leg_index + 1}."
                    ),
                    db.json_value(ev),
                ),
            )
        db.execute("UPDATE jobs SET status='computed',error=NULL WHERE id=?", (job_id,))
        return {
            "result": payload,
            "findings": db.execute("SELECT * FROM findings WHERE job_id=?", (job_id,)),
        }

    @app.get("/health")
    def health():
        try:
            db.execute("SELECT 1 AS ok")
            db_state = "available"
        except (RuntimeError, OSError, sqlite3.Error):
            db_state = "unavailable"
        env_file = read_env_file()
        key_available = fixture_active or bool(
            settings.fireworks_api_key
            or os.getenv("FIREWORKS_API_KEY")
            or env_file.get("FIREWORKS_API_KEY")
        )
        return {
            "status": "ok" if db_state == "available" else "degraded",
            "database": db_state,
            "model_access": "development_fixture"
            if fixture_active
            else "available"
            if key_available
            else "unavailable",
            "model_access_reason": None
            if key_available
            else "FIREWORKS_API_KEY is not configured.",
            "development_fixture_active": fixture_active,
        }

    @app.post("/auth/register", status_code=201)
    def register(body: Credentials):
        email = str(body.email).lower()
        if db.execute("SELECT id FROM users WHERE email=?", (email,)):
            raise HTTPException(409, "An account with this email already exists.")
        user_id = str(uuid.uuid4())
        db.execute(
            "INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
            (user_id, email, _passwords.hash(body.password), now()),
        )
        return {"token": token_for(user_id), "user": {"id": user_id, "email": email}}

    @app.post("/auth/login")
    def login(body: Credentials, request: Request):
        identity = str(body.email).lower()
        with _login_lock:
            attempts = [x for x in _login_attempts.get(identity, []) if time.time() - x < 60]
            if len(attempts) >= 5:
                raise HTTPException(429, "Too many login attempts. Wait one minute and try again.")
            attempts.append(time.time())
            _login_attempts[identity] = attempts
        rows = db.execute("SELECT * FROM users WHERE email=?", (identity,))
        if not rows or not _passwords.verify(body.password, rows[0]["password_hash"]):
            raise HTTPException(401, "Email or password is incorrect.")
        _login_attempts.pop(identity, None)
        return {"token": token_for(rows[0]["id"]), "user": {"id": rows[0]["id"], "email": identity}}

    @app.get("/auth/me")
    def me(authorization: str | None = Header(default=None)):
        return current_user(authorization)

    @app.post("/jobs", status_code=201)
    def create_job(body: CreateJob, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        if body.mode not in {"surveyor", "verify"} or not 100 <= body.tolerance <= 100_000:
            raise HTTPException(422, "Mode or tolerance is invalid.")
        job_id, document_id = str(uuid.uuid4()), str(uuid.uuid4())
        storage_key = f"{user['id']}/{job_id}/original"
        if (body.start_easting_m is None) != (body.start_northing_m is None):
            raise HTTPException(422, "Start easting and northing must be supplied together.")
        if body.coordinate_system_epsg is not None and (
            body.start_easting_m is None or body.start_northing_m is None
        ):
            raise HTTPException(
                422, "Coordinate-system plausibility needs EPSG and start coordinates."
            )
        verification_inputs = {
            "stated_area_m2": body.stated_area_m2,
            "coordinate_system_epsg": body.coordinate_system_epsg,
            "start_easting_m": body.start_easting_m,
            "start_northing_m": body.start_northing_m,
        }
        db.execute(
            "INSERT INTO jobs(id,user_id,mode,status,tolerance,tolerance_source,created_at,verification_inputs) VALUES(?,?,?,?,?,?,?,?)",
            (
                job_id,
                user["id"],
                body.mode,
                "uploaded",
                body.tolerance,
                body.tolerance_source,
                now(),
                db.json_value(verification_inputs),
            ),
        )
        db.execute(
            "INSERT INTO documents(id,job_id,storage_key) VALUES(?,?,?)",
            (document_id, job_id, storage_key),
        )
        upload_token = jwt.encode(
            {"sub": user["id"], "job": job_id, "exp": int(time.time()) + 3600},
            settings.session_secret,
            algorithm="HS256",
        )
        return {
            "id": job_id,
            "status": "uploaded",
            "upload_url": f"/uploads/{job_id}",
            "upload_token": upload_token,
            "tolerance": {"ratio": body.tolerance, "source": body.tolerance_source},
        }

    @app.get("/jobs")
    def list_jobs(q: str = "", authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        rows = db.execute(
            "SELECT id,mode,status,tolerance,tolerance_source,created_at,error FROM jobs WHERE user_id=? ORDER BY created_at DESC",
            (user["id"],),
        )
        if q:
            needle = q.casefold()
            rows = [
                row
                for row in rows
                if needle in row["id"].casefold() or needle in row["status"].casefold()
            ]
        return {"jobs": rows}

    @app.put("/uploads/{job_id}", status_code=204)
    async def upload(
        job_id: str,
        request: Request,
        upload_token: str = Header(alias="X-Upload-Token"),
    ):
        try:
            grant = jwt.decode(upload_token, settings.session_secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise HTTPException(401, "Upload link is invalid or expired.") from exc
        if grant.get("job") != job_id:
            raise HTTPException(403, "Upload link does not match this job.")
        owner = db.execute("SELECT user_id FROM jobs WHERE id=?", (job_id,))
        if not owner:
            raise HTTPException(404, "Job not found.")
        if grant.get("sub") != owner[0]["user_id"]:
            raise HTTPException(403, "Upload link does not match this job owner.")
        data = await request.body()
        filename = request.headers.get("x-filename", "upload.png")
        content_type = request.headers.get("content-type", "image/png")
        try:
            from engine.extraction import validate_upload

            validate_upload(data, filename)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        document = db.execute("SELECT storage_key FROM documents WHERE job_id=?", (job_id,))
        if not document:
            raise HTTPException(404, "Job not found.")
        objects.put(document[0]["storage_key"], data)
        db.execute(
            "UPDATE documents SET uploaded=1,content_type=? WHERE job_id=?", (content_type, job_id)
        )
        return Response(status_code=204)

    @app.post("/jobs/{job_id}/extract")
    def start_extract(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        owned_job(job_id, user)
        configured_key = (
            settings.fireworks_api_key
            or os.getenv("FIREWORKS_API_KEY")
            or read_env_file().get("FIREWORKS_API_KEY")
        )
        if not configured_key and not fixture_active and model_client is None:
            raise HTTPException(
                503,
                "Extraction unavailable: FIREWORKS_API_KEY is not configured. No model result was produced.",
            )
        document = db.execute("SELECT * FROM documents WHERE job_id=?", (job_id,))
        if not document or not document[0]["uploaded"]:
            raise HTTPException(409, "Upload a readable image before starting extraction.")
        db.execute("UPDATE jobs SET status='extracting',error=NULL WHERE id=?", (job_id,))

        def stream():
            yield 'event: stage\ndata: {"stage":"preprocess","label":"Preparing scan"}\n\n'
            yield 'event: stage\ndata: {"stage":"layout","label":"Finding survey table regions"}\n\n'
            yield 'event: stage\ndata: {"stage":"reading","label":"Reading values in parallel"}\n\n'

            class Recorder:
                def __init__(self):
                    self.calls = 0
                    self.successes = 0
                    self.failures: list[Exception] = []

                def log_failure(self, name: str, started: float, exc: Exception) -> None:
                    self.failures.append(exc)
                    db.execute(
                        "INSERT INTO extraction_passes(id,job_id,model,params,raw_json,latency_ms) VALUES(?,?,?,?,?,?)",
                        (
                            str(uuid.uuid4()),
                            job_id,
                            name,
                            db.json_value({"prompt": "extraction", "error": type(exc).__name__}),
                            None,
                            (time.perf_counter() - started) * 1000,
                        ),
                    )

                def log_success(self, name: str, started: float, raw: str) -> None:
                    self.successes += 1
                    db.execute(
                        "INSERT INTO extraction_passes(id,job_id,model,params,raw_json,latency_ms) VALUES(?,?,?,?,?,?)",
                        (
                            str(uuid.uuid4()),
                            job_id,
                            name,
                            db.json_value({"prompt": "extraction"}),
                            raw,
                            (time.perf_counter() - started) * 1000,
                        ),
                    )

                def vision_read(self, image: bytes, *, prompt: str, schema: dict) -> str:
                    self.calls += 1
                    started = time.perf_counter()
                    name = getattr(client, "model", None) or type(client).__name__
                    try:
                        raw = client.vision_read(image, prompt=prompt, schema=schema)
                    except Exception as exc:
                        self.log_failure(name, started, exc)
                        if not isinstance(exc, HTTPError) or exc.code != 429:
                            raise
                        time.sleep(0.25)
                        self.calls += 1
                        retry_started = time.perf_counter()
                        try:
                            raw = client.vision_read(image, prompt=prompt, schema=schema)
                        except Exception as retry_exc:
                            self.log_failure(name, retry_started, retry_exc)
                            raise retry_exc from None
                        self.log_success(name, retry_started, raw)
                        return raw
                    self.log_success(name, started, raw)
                    return raw

            try:
                content = objects.get(document[0]["storage_key"])
                ext_map = {
                    "image/jpeg": "upload.jpg",
                    "image/jpg": "upload.jpg",
                    "image/tiff": "upload.tiff",
                    "image/bmp": "upload.bmp",
                }
                filename = ext_map.get(
                    (document[0].get("content_type") or "").split(";", 1)[0].strip().lower(),
                    "upload.png",
                )
                from engine.extraction import preprocess, validate_upload

                processed = preprocess(validate_upload(content, filename))
                processed_key = f"{user['id']}/{job_id}/processed.png"
                objects.put(processed_key, processed.image)
                db.execute(
                    "UPDATE documents SET processed_key=? WHERE job_id=?",
                    (processed_key, job_id),
                )
                recorder = Recorder()
                result = extract_traverse(content, filename, recorder)
                if recorder.calls and not recorder.successes:
                    if any(isinstance(exc, TimeoutError) for exc in recorder.failures):
                        raise TimeoutError("All model calls timed out.")
                    if any(
                        isinstance(exc, HTTPError) and exc.code == 429 for exc in recorder.failures
                    ):
                        from engine.extraction import ProviderRateLimitError

                        raise ProviderRateLimitError(
                            "Provider rate limit persisted after one retry."
                        )
                    raise RuntimeError("All model passes failed.")
                yield 'event: stage\ndata: {"stage":"consensus","label":"Checking agreement and constraints"}\n\n'
                for i, leg in enumerate(result["legs"]):
                    for name in ("bearing_dms", "distance_m"):
                        value = leg[name]
                        field_id = str(uuid.uuid4())
                        path = f"legs.{i}.{name}"
                        db.execute(
                            "INSERT INTO fields(id,job_id,path,consensus_value,candidates,uncertain,bbox) VALUES(?,?,?,?,?,?,?)",
                            (
                                field_id,
                                job_id,
                                path,
                                json.dumps(value["value"]) if value["value"] is not None else None,
                                db.json_value(
                                    [{"value": value["value"], "uncertain": value["uncertain"]}]
                                ),
                                int(value["uncertain"]),
                                db.json_value(value["bbox"]),
                            ),
                        )
                db.execute("UPDATE jobs SET status='review' WHERE id=?", (job_id,))
                yield 'event: complete\ndata: {"status":"review"}\n\n'
            except Exception as exc:  # noqa: BLE001 - return provider failures as explicit job errors
                if isinstance(exc, TimeoutError):
                    safe = "Model call timed out. No values were accepted; retry the extraction."
                elif (
                    isinstance(exc, HTTPError)
                    and exc.code == 429
                    or type(exc).__name__ == "ProviderRateLimitError"
                ):
                    safe = "Provider rate limit persisted after a retry. No values were accepted; retry shortly."
                else:
                    safe = "Model provider failed while extracting. No values were accepted; retry the extraction."
                db.execute("UPDATE jobs SET status='failed',error=? WHERE id=?", (safe, job_id))
                yield (
                    "event: error\ndata: "
                    + json.dumps({"message": safe, "detail": type(exc).__name__})
                    + "\n\n"
                )

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        job = owned_job(job_id, user)
        job["verification_inputs"] = decode_json(job.get("verification_inputs") or "{}")
        fields = db.execute("SELECT * FROM fields WHERE job_id=? ORDER BY path", (job_id,))
        for field in fields:
            field["consensus_value"] = (
                json.loads(field["consensus_value"]) if field["consensus_value"] else None
            )
            field["candidates"] = decode_json(field["candidates"])
            field["bbox"] = decode_json(field["bbox"]) if field["bbox"] else None
        legs = db.execute("SELECT * FROM legs WHERE job_id=? ORDER BY seq", (job_id,))
        results = db.execute(
            "SELECT * FROM results WHERE job_id=? ORDER BY created_at DESC LIMIT 1", (job_id,)
        )
        if results:
            results[0]["payload"] = decode_json(results[0]["payload"])
            if results[0]["precision_denominator"] == float("inf"):
                results[0]["precision_denominator"] = "Infinity"
        findings = db.execute("SELECT * FROM findings WHERE job_id=?", (job_id,))
        for item in findings:
            item["evidence"] = decode_json(item["evidence"])
        return {
            "job": job,
            "fields": fields,
            "legs": legs,
            "result": results[0] if results else None,
            "findings": findings,
        }

    @app.get("/jobs/{job_id}/image")
    def get_job_image(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        owned_job(job_id, user)
        rows = db.execute(
            "SELECT storage_key,content_type FROM documents WHERE job_id=?", (job_id,)
        )
        if not rows or not rows[0]["content_type"]:
            raise HTTPException(404, "Uploaded scan not found.")
        return Response(
            objects.get(rows[0]["storage_key"]),
            media_type=rows[0]["content_type"],
            headers={"Cache-Control": "private, no-store"},
        )

    @app.patch("/jobs/{job_id}/fields/{field_id}")
    def update_field(
        job_id: str,
        field_id: str,
        body: FieldUpdate,
        authorization: str | None = Header(default=None),
    ):
        user = current_user(authorization)
        job = owned_job(job_id, user)
        rows = db.execute("SELECT * FROM fields WHERE id=? AND job_id=?", (field_id, job_id))
        if not rows:
            raise HTTPException(404, "Field not found.")
        item = rows[0]
        name = item["path"].rsplit(".", 1)[-1]
        value = str(body.value)
        try:
            if name == "bearing_dms":
                parse_bearing(value)
            elif name == "distance_m" and not (0 < float(body.value) <= 1_000_000):
                raise ValueError("Distance must be positive and no greater than 1,000,000 metres.")
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, f"Invalid {name}: {exc}") from exc
        db.execute(
            "UPDATE fields SET consensus_value=?,uncertain=0,confirmed_by_user=? WHERE id=?",
            (json.dumps(body.value), int(body.confirm), field_id),
        )
        db.execute("DELETE FROM legs WHERE job_id=?", (job_id,))
        db.execute("DELETE FROM results WHERE job_id=?", (job_id,))
        db.execute("DELETE FROM findings WHERE job_id=?", (job_id,))
        db.execute("UPDATE jobs SET status='review' WHERE id=?", (job_id,))
        all_fields = db.execute("SELECT * FROM fields WHERE job_id=?", (job_id,))
        ready = bool(all_fields) and all(
            not f["uncertain"] and f["confirmed_by_user"] for f in all_fields
        )
        if ready:
            by_leg: dict[int, dict[str, Any]] = {}
            for f in all_fields:
                _, idx, field_name = f["path"].split(".")
                by_leg.setdefault(int(idx), {})[field_name] = json.loads(f["consensus_value"])
            db.execute("DELETE FROM legs WHERE job_id=?", (job_id,))
            for i, fields in sorted(by_leg.items()):
                if {"bearing_dms", "distance_m"} <= fields.keys():
                    db.execute(
                        "INSERT INTO legs(id,job_id,seq,bearing,distance) VALUES(?,?,?,?,?)",
                        (
                            str(uuid.uuid4()),
                            job_id,
                            i,
                            str(fields["bearing_dms"]),
                            float(fields["distance_m"]),
                        ),
                    )
            db.execute("UPDATE jobs SET status='review' WHERE id=?", (job_id,))
            if db.execute("SELECT COUNT(*) AS n FROM legs WHERE job_id=?", (job_id,))[0]["n"] >= 3:
                compute(job_id, job["tolerance"])
        return {
            "id": field_id,
            "value": body.value,
            "confirmed": body.confirm,
            "all_confirmed": ready,
        }

    @app.post("/jobs/{job_id}/compute")
    def compute_job(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        job = owned_job(job_id, user)
        return compute(job_id, job["tolerance"])

    @app.post("/jobs/{job_id}/corrections")
    def apply_correction(
        job_id: str, body: Correction, authorization: str | None = Header(default=None)
    ):
        user = current_user(authorization)
        job = owned_job(job_id, user)
        legs = db.execute("SELECT * FROM legs WHERE job_id=? ORDER BY seq", (job_id,))
        if body.leg_index >= len(legs) or body.correction_type not in {"distance", "bearing"}:
            raise HTTPException(422, "Correction candidate is invalid.")
        parsed = [Leg(parse_bearing(x["bearing"]), x["distance"]) for x in legs]
        ranking = rank_blunder_candidates(parsed, tolerance_denominator=job["tolerance"])
        choice = next(
            (
                x
                for x in ranking.candidates
                if x.leg_index == body.leg_index and x.correction_type == body.correction_type
            ),
            None,
        )
        if choice is None:
            raise HTTPException(404, "Correction candidate not found.")
        selected = legs[body.leg_index]
        if body.correction_type == "distance":
            db.execute(
                "UPDATE legs SET distance=? WHERE id=?",
                (selected["distance"] - choice.distance_correction_m, selected["id"]),
            )
        else:
            degrees = (parse_bearing(selected["bearing"]) - choice.bearing_correction_deg) % 360
            deg = int(degrees)
            minutes_float = (degrees - deg) * 60
            minutes = int(minutes_float)
            seconds = (minutes_float - minutes) * 60
            bearing_text = f"{deg}d{minutes:02d}'{seconds:05.2f}\""
            db.execute("UPDATE legs SET bearing=? WHERE id=?", (bearing_text, selected["id"]))
        return compute(job_id, job["tolerance"])

    @app.get("/jobs/{job_id}/export.csv")
    def export_csv(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        owned_job(job_id, user)
        rows = db.execute(
            "SELECT payload FROM results WHERE job_id=? ORDER BY created_at DESC LIMIT 1", (job_id,)
        )
        if not rows:
            raise HTTPException(409, "Compute the traverse before exporting coordinates.")
        payload = decode_json(rows[0]["payload"])
        return Response(
            export_coordinates(payload["adjusted_points_ne_m"]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="beaconcheck-{job_id}.csv"'},
        )

    @app.post("/jobs/{job_id}/import.csv")
    async def import_csv(
        job_id: str, request: Request, authorization: str | None = Header(default=None)
    ):
        user = current_user(authorization)
        owned_job(job_id, user)
        rows = db.execute(
            "SELECT payload FROM results WHERE job_id=? ORDER BY created_at DESC LIMIT 1", (job_id,)
        )
        if not rows:
            raise HTTPException(409, "Compute the traverse before checking coordinate CSV.")
        try:
            imported = import_coordinates((await request.body()).decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        expected = decode_json(rows[0]["payload"])["adjusted_points_ne_m"]
        exact = len(imported) == len(expected) and all(
            north == expected_north and east == expected_east
            for (_, north, east), (expected_north, expected_east) in zip(imported, expected)
        )
        return {"coordinates": imported, "exact_match": exact}

    @app.post("/jobs/{job_id}/report")
    def report(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        job = owned_job(job_id, user)
        rows = db.execute(
            "SELECT payload FROM results WHERE job_id=? ORDER BY created_at DESC LIMIT 1", (job_id,)
        )
        if not rows:
            raise HTTPException(409, "Compute the traverse before generating a report.")
        payload = decode_json(rows[0]["payload"])
        content = render_pdf(job_id, job, payload, db, objects, computation_sheet=False)
        key = f"{user['id']}/{job_id}/report.pdf"
        objects.put(key, content)
        db.execute(
            "INSERT INTO reports(id,job_id,pdf_key,limits_statement_version) VALUES(?,?,?,?)",
            (str(uuid.uuid4()), job_id, key, "1"),
        )
        return Response(
            content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="beaconcheck-{job_id}.pdf"'},
        )

    @app.get("/jobs/{job_id}/computation.pdf")
    def computation_sheet(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        job = owned_job(job_id, user)
        rows = db.execute(
            "SELECT payload FROM results WHERE job_id=? ORDER BY created_at DESC LIMIT 1", (job_id,)
        )
        if not rows:
            raise HTTPException(409, "Compute the traverse before generating a computation sheet.")
        content = render_pdf(
            job_id, job, decode_json(rows[0]["payload"]), db, objects, computation_sheet=True
        )
        return Response(
            content,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="beaconcheck-{job_id}-computation.pdf"'
            },
        )

    @app.delete("/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str, authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        owned_job(job_id, user)
        rows = db.execute(
            "SELECT storage_key,processed_key FROM documents WHERE job_id=?", (job_id,)
        )
        reports = db.execute("SELECT pdf_key FROM reports WHERE job_id=?", (job_id,))
        for row in rows:
            for key in (row["storage_key"], row["processed_key"]):
                if key:
                    objects.delete(key)
        for report_row in reports:
            objects.delete(report_row["pdf_key"])
        db.execute("DELETE FROM jobs WHERE id=? AND user_id=?", (job_id, user["id"]))
        return Response(status_code=204)

    @app.delete("/account", status_code=204)
    def delete_account(authorization: str | None = Header(default=None)):
        user = current_user(authorization)
        jobs = db.execute("SELECT id FROM jobs WHERE user_id=?", (user["id"],))
        for job in jobs:
            rows = db.execute(
                "SELECT storage_key,processed_key FROM documents WHERE job_id=?", (job["id"],)
            )
            reports = db.execute("SELECT pdf_key FROM reports WHERE job_id=?", (job["id"],))
            for item in rows:
                for key in (item["storage_key"], item["processed_key"]):
                    if key:
                        objects.delete(key)
            for item in reports:
                objects.delete(item["pdf_key"])
        db.execute("DELETE FROM users WHERE id=?", (user["id"],))
        return Response(status_code=204)

    return app


app = FastAPI(title="BeaconCheck API")
