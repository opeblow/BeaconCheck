# Build log

## 2026-12-15 — Phase 0: Scaffold

Built the initial repository layout, README skeleton, environment example, ignore rules, pytest/Ruff configuration, CI workflow, and runnable empty-suite check.

Files: README.md, BUILD_LOG.md, .env.example, .gitignore, pyproject.toml, .github/workflows/ci.yml, tests/__init__.py, tests/test_scaffold.py; source PRD: Traverse engine PRD and system design.pdf.
Commit: c176c0fb801f69572eebdf35e281f635cbd9ed26


## 2026-12-15 - Phase 1: Geodesy engine

Built DMS whole-circle/quadrant parsing, leg components, closure and precision, Bowditch adjustment, coordinates, shoelace area, ranked distance/bearing slip candidates, common-slip tie-breaks, and EPSG/Nigeria-boundary plausibility checks. Added hand-computed analytical cases, property checks, seeded-error reporting, pending fixture marker, CRS/data provenance, and install/test/lint setup.

Measured seeded ranking: distance slips true leg first 10/12 and top three 12/12; bearing slips first 10/12 and top three 12/12. Test suite: 31 passed, 1 skipped (hand-solved fixtures pending). Ruff lint/format passed; editable install succeeded on Python 3.14. Python 3.11 CI has not run locally.

Files: engine/geodesy.py, engine/__init__.py, engine/data/nigeria_admin0.geojson, engine/data/README.md, tests/test_engine.py, tests/fixtures/README.md, pyproject.toml, .github/workflows/ci.yml, README.md, docs/GEODESY-SOURCES.md, .gitignore, api/.gitkeep, web/.gitkeep, eval/.gitkeep.

Open item: tolerance default remains the PRD's configurable 1:5000; statutory standard/class variations need confirmation before reports claim legal compliance. See `docs/TOLERANCE_NOTES.md` for the exact Kogi State provision recorded as an unconfirmed candidate.
Commit: 15d1689a839c6c5488aab4120f5893cf32f67740


## 2026-12-15 - Phase 2: Synthetic extraction evaluation harness (live model gate pending)

Built a Fireworks multimodal evaluation harness, strict JSON parsing, per-field exact/tolerance scoring, wrong-value and failure accounting, latency reporting, and nine generated synthetic table images with separate ground truth. Added mocked inference success/failure tests and run instructions. OpenCV was added for deterministic synthetic image rendering and planned scan preprocessing; its rationale is also in the implementation commit message.

Verification: editable install succeeded; Ruff lint/format passed; 40 tests passed and 1 hand-solved fixture test skipped. Dry-run loaded the synthetic set and printed all model metrics as not measured. No live Fireworks requests were made; model ranking and real-page accuracy remain unverified. Phase 2 gate: **live evaluation pending: no API key**. Seeded engine ranking remains distance first 10/12 and top three 12/12; bearing first 10/12 and top three 12/12.

Files: eval/README.md, eval/__init__.py, eval/generate_synthetic.py, eval/harness.py, eval/samples/*.png, eval/truth/*.json, tests/test_eval.py, README.md, pyproject.toml.
Implementation commit: b7f2025d5192aa68524588aed76c231164a7fe6b

## 2026-12-15 - Phase 3: Extraction pipeline (mock gate verification in progress)

Added a narrow `ModelClient.vision_read` protocol and Fireworks adapter that reads `FIREWORKS_API_KEY` and `FIREWORKS_MODEL` from environment or `.env`, with explicit missing-configuration errors. The extraction path validates image format, dimensions and size; runs OpenCV denoising and adaptive thresholding; discovers layout row regions; invokes three concurrent extraction passes; strictly validates response shape and bounds; preserves per-field disagreement as uncertain; validates bearing/distance constraints; and makes targeted field rereads. Reports carry every field's bounding box and tolerance value/source metadata. Added scripted mock coverage for agreement, disagreement, malformed JSON/schema, timeouts, rate-limit failures, and constraint violations. Hand-solved fixture test remains pending user-provided fixtures.

Phase 2 gate remains **live evaluation pending: no API key**. No live model requests, selected model, or real-model accuracy/latency measurement. Boundary data provenance is documented: geoBoundaries / GRID3, Nigeria ADM0 represented 2022, CC BY 4.0; source and snapshot URLs are in README and `engine/data/README.md`. The 1:3000 figure is documented only as an unconfirmed Kogi State candidate in `docs/TOLERANCE_NOTES.md`.

Verification: `python -m pytest -q --tb=short --basetemp .pytest-temp` passed (49 passed, 1 skipped; hand-solved fixtures pending). Ruff lint and format checks passed. Tests ran on Python 3.14; Python 3.11 CI has not run locally. No real-model accuracy or latency has been measured.

Phase 3 gate: **passed with the mock client**. No live model requests were made. Phase 2 live evaluation remains pending because there is no API key.

## 2026-12-15 - Phase 4: API and data

Added the FastAPI job service and versioned Postgres migration for users, jobs, documents, extraction passes, fields, confirmed legs, results, findings, and reports. SQLite runs only in the shared data adapter for local development/tests; Docker was not installed in this environment, so no local Postgres container was started. Production requires Postgres and S3-compatible storage. Added local filesystem storage, Argon2 password hashing, signed HS256 sessions and upload grants, login rate limits, owner-filtered job access, SSE stage events, image preprocessing/storage, field review, confirmed-only deterministic compute, corrections, PDF/CSV export, and cascading job/account data deletion.

Development fixture extraction runs only when both `APP_ENV=development` and the explicit `TRAVERSE_ENV=development` are set. Health identifies fixture mode; production API startup rejects the flag and injected non-Fireworks clients. Without a Fireworks key, health reports model access unavailable and extraction returns a specific 503 response. No live model calls were made.

Verification: combined Python suite passed (57 passed, 1 skipped; hand-solved fixtures pending); Ruff lint and formatting passed. Playwright production-build fixture-flag test is part of Phase 5 verification. Postgres runtime was not exercised because Docker/Postgres was unavailable.

Phase 4 gate: **passed against the local SQLite adapter**. The production Postgres target and live S3-compatible provider remain unverified in this environment.
