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

## 2026-12-15 - Phase 3: Extraction pipeline

Added a narrow `ModelClient.vision_read` protocol and Fireworks adapter that reads `FIREWORKS_API_KEY` and `FIREWORKS_MODEL` from environment or `.env`, with explicit missing-configuration errors. The extraction path validates image format, dimensions and size; runs OpenCV denoising and adaptive thresholding; discovers layout row regions; invokes three concurrent extraction passes; strictly validates response shape and bounds; preserves per-field disagreement as uncertain; validates bearing/distance constraints; and makes targeted field rereads. Reports carry every field's bounding box and tolerance value/source metadata. Added scripted mock coverage for agreement, disagreement, malformed JSON/schema, timeouts, rate-limit failures, and constraint violations. Hand-solved fixture test remains pending user-provided fixtures.

Phase 2 gate remains **live evaluation pending: no API key**. No live model requests, selected model, or real-model accuracy/latency measurement. Boundary data provenance is documented: geoBoundaries / GRID3, Nigeria ADM0 represented 2022, CC BY 4.0; source and snapshot URLs are in README and `engine/data/README.md`. The 1:3000 figure is documented only as an unconfirmed Kogi State candidate in `docs/TOLERANCE_NOTES.md`.

Verification: `python -m pytest -q --tb=short --basetemp .pytest-temp` passed (49 passed, 1 skipped; hand-solved fixtures pending). Ruff lint and format checks passed. Tests ran on Python 3.14; Python 3.11 CI has not run locally. No real-model accuracy or latency has been measured.

Phase 3 gate: **passed with the mock client**. No live model requests were made. Phase 2 live evaluation remains pending because there is no API key.

## 2026-12-15 - Phase 4: API and data

Added the FastAPI job service and versioned Postgres migration for users, jobs, documents, extraction passes, fields, confirmed legs, results, findings, and reports. SQLite runs only in the shared data adapter for local development/tests; Docker was not installed in this environment, so no local Postgres container was started. Production requires Postgres and S3-compatible storage. Added local filesystem storage, Argon2 password hashing, signed HS256 sessions and upload grants, login rate limits, owner-filtered job access, SSE stage events, image preprocessing/storage, field review, confirmed-only deterministic compute, corrections, PDF/CSV export, and cascading job/account data deletion.

Development fixture extraction runs only when both `APP_ENV=development` and the explicit `TRAVERSE_ENV=development` are set. Health identifies fixture mode; production API startup rejects the flag and injected non-Fireworks clients. Without a Fireworks key, health reports model access unavailable and extraction returns a specific 503 response. No live model calls were made.

Verification: combined Python suite passed (57 passed, 1 skipped; hand-solved fixtures pending); Ruff lint and formatting passed. Playwright production-build fixture-flag test is part of Phase 5 verification. Postgres runtime was not exercised because Docker/Postgres was unavailable.

Phase 4 gate: **passed against the local SQLite adapter**. The production Postgres target and live S3-compatible provider remain unverified in this environment.

## 2026-12-15 - Phase 5: Web app

Built the Next.js and TypeScript web app with paper/ink design tokens, one survey-orange accent, pass/fail colors, accessible contrast, visible keyboard focus, and phone-first upload/review. Added reusable status, finding, export, overlay and editable-table components; Home/upload, Review, Result, Jobs, and Settings screens; source-linked bounding-box overlays, uncertain-cell ordering and disabled confirm-all control; adjusted traverse plot with raw and adjusted lines, exaggerated orange misclosure vector and beacon labels; tolerance source and account/data deletion controls. Development fixture screens retain the persistent “Development fixture: not a real model result” banner.

Verification: `npm test` passed all 5 Playwright tests, including the mock-fixture upload/review/compute/report lifecycle, uncertain-cell confirmation guard, production fixture-flag build rejection, 4.5:1 contrast check, and 40 screen/state captures at 390px and 1440px plus the phone scan-view capture. `npm run build` passed (Next.js production build and TypeScript). Reviewed full screen captures and contact sheets for Home, Review, Result, Jobs and Settings at both viewport sizes. Simplified empty-state copy where it repeated the surrounding panel; no remaining screen appeared templated or cramped in the reviewed captures.

Phase 5 gate: **passed**. Screenshots are in `web/screenshots/phone/` and `web/screenshots/laptop/`; visual review sheets are in `web/screenshots/review/`. No live model calls or real-model accuracy/latency measurements have been made. Phase 2 remains **live evaluation pending: no API key**; hand-solved fixtures and real sample pages remain pending user-provided inputs.

## 2026-12-16 - Phase 6: Reports and export

Session agent: Codex (GPT-6). Launcher: API-hosted Codex workspace; Nexus launcher identity and dashboard usage were not exposed, so no Nexus usage is claimed. Earlier phases may have been built outside Nexus.

Added Verify-mode closure/tolerance, confirmed-field internal consistency, computed-area versus stated-area, and coordinate-system plausibility findings. Verify wording uses only “inconsistent with” and “could not confirm” language. PDF report generation now requires a non-empty limits statement and includes it first, the source scan, extracted value/source boxes, configured tolerance and its source, computation formulas/inputs, Bowditch corrections, adjusted coordinates and findings. Added a computation sheet and decimal round-trip coordinate CSV with a matching re-import endpoint.

Verification: Python suite passed (65 passed, 2 skipped; no hand-solved fixtures supplied and no Postgres URL supplied). PDF report and computation-sheet pages were rendered from the mock lifecycle and visually inspected; report is two pages and the computation sheet one page. Preview images: `docs/phase6-report-preview/`. No Phase 6 live model calls.

Phase 6 gate: **passed for the local mock/SQLite path**. Postgres runtime, real model results, real sample pages and fixture results remain unverified or pending owner input.

Phase 6 follow-up review: preserved the uploaded source image's aspect ratio in PDF reports and made successful Verify findings use the approved “could not confirm” wording. Re-ran the Python suite: 65 passed, 2 skipped. Visual PDF previews were re-rendered and inspected.

## 2026-12-16 - Phase 7: Hardening and deployment readiness

Session agent: Codex (GPT-6). Launcher: API-hosted Codex workspace; Nexus launcher identity and dashboard usage were not exposed, so no Nexus usage is claimed. Earlier phases may have been built outside Nexus.

Added API end-to-end cases for a timed-out/killed mock call, malformed JSON, provider 429 retry/failure, corrupt and oversized scans, and expired sessions. Kept the production API/build fixture-flag refusal checks. Added idempotent SQLite migration coverage and an isolated-schema PostgreSQL migration test that skips unless `DATABASE_URL` is PostgreSQL. Added capped/dry-run Fireworks evaluation, per-fixture reporting, and environment preflight commands. Added Railway IaC for Postgres, private S3-compatible bucket and API settings, Vercel configuration, the deployment runbook, health and post-deploy smoke instructions. The wheel build includes `api/` and both packaged migrations.

Verification: Python suite **65 passed, 2 skipped** (hand-solved fixture test and Postgres integration test; both require owner inputs). Playwright **5 passed**, including production-build refusal and all 40 phone/laptop screen-state captures. Next.js production build passed. Ruff lint and format checks passed. `python scripts/live_eval.py` refused with a plain missing-key message and made no provider request; `--dry-run` showed nine planned requests, hard cap 100, and zero provider requests. `scripts/preflight.py` ran its Python and Playwright suites successfully and correctly marked the absent model key, model selection, database and cloud storage as failures; the hand-solved fixtures were blocked. PostgreSQL was not run.

Phase 7 local gate: **passed** for mock/SQLite/API and Playwright paths. Fireworks, actual Postgres, S3-compatible provider, Vercel/Railway deployment, real sample pages, hand-solved fixtures, and the post-deploy smoke test remain unverified or blocked on owner inputs/accounts.

## 2026-12-16 - Phase 8: Submission readiness

Session agent: Codex (GPT-6). Launcher: API-hosted Codex workspace; Nexus launcher identity and dashboard usage were not exposed, so no Nexus usage is claimed. Earlier phases may have been built outside Nexus.

Walked each PRD Section 15 checklist item and wrote `docs/READY.md` with repo-verified items, the one next action for each external blocker, and the actions only the owner can take. It distinguishes the repo's local verification from unverified public deployment, Nexus usage, real-model/real-page evaluation, Postgres execution, and user-submitted demo evidence. File-format locations for real evaluation pages and hand-solved fixtures are linked to their schema notes.

Phase 8 preparation gate: **documented**. Submission itself remains blocked on the owner actions in `docs/READY.md`.
