# Traverse

Traverse reads survey field books and plans, extracts closed bearing-and-distance traverses, computes them with a deterministic geodesy engine, and reports verification findings.

**Current status:** Phases 1–5 are implemented and their local gates pass. Phase 2 live evaluation remains **pending: no API key**. Phase 3 extraction is exercised with a mockable `ModelClient`; Phase 4's API lifecycle tests use the mock client; Phase 5 Playwright flows use the explicitly flagged development fixture. No real-model accuracy or latency has been measured and no model has been selected.

## Repository layout

- `engine/`: deterministic traverse calculations and CRS plausibility checks
- `engine/extraction.py`, `engine/model_client.py`: validated scan extraction and the narrow vision model boundary
- `api/`: FastAPI application, shared data layer, PostgreSQL migration, and object storage adapters
- `web/`: Next.js and TypeScript interface with Playwright flows and reviewed screenshots
- `eval/`: synthetic image generation and Fireworks vision-model evaluation harness
- `docs/`: product and technical notes
- `tests/fixtures/`: hand-verified, synthetic or consented traverse fixtures

## Install and verify the engine

Requires Python 3.11 or newer.

```powershell
python -m pip install -e ".[dev]"
python -m pytest -s -q
python -m ruff check engine eval tests
python -m ruff format --check engine eval tests
```

The engine computes northing/easting components, misclosure, precision against a configurable tolerance (default 1:5000), Bowditch adjustment, adjusted coordinates, shoelace area, and ranked distance/bearing slip candidates. It resolves supported Minna CRS codes through pyproj and checks transformed coordinates against the Nigeria country boundary and CRS area of use.

Language models will read images and write explanations. They will not compute or adjust survey values.

## Included boundary data

`engine/data/nigeria_admin0.geojson` is the geoBoundaries gbOpen Nigeria ADM0 boundary (boundary ID `NGA-ADM0-39225661`, represented year 2022), attributed by geoBoundaries to GRID3. The checked-in 311,634-byte file came from the fixed snapshot [download URL](https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/NGA/ADM0/geoBoundaries-NGA-ADM0.geojson); its [metadata record](https://www.geoboundaries.org/api/current/gbOpen/NGA/ADM0/) identifies the license as Creative Commons Attribution 4.0 International (CC BY 4.0). Redistribution is permitted under that license with attribution. Attribution: geoBoundaries / GRID3. This is a plausibility boundary, not a legal cadastral boundary. See [data notes](engine/data/README.md).

## Measured engine checks

The deterministic seeded-error tests used 12 distance-slip cases and 12 bearing-slip cases across two analytically closed traverse shapes. The true leg ranked first in 10/12 cases and in the top three in 12/12 for each slip type. These are small synthetic engine checks, not extraction accuracy or field performance measurements. Pytest reports the measured rates when run with `-s`.

The hand-solved fixture test is pending user-provided cases. When they are added under `tests/fixtures/`, run them first; any failure is an engine bug and expected values must not be changed to hide it. Until then, engine checks use analytical cases only.

## Extraction evaluation status

The evaluation harness includes nine explicitly synthetic raster pages: three analytically specified traverse tables rendered in clean, rotated/noisy, and low-contrast variants. It compares exact bearing text and distances within 0.001 m, reports wrong predicted field values, per-call failures, and mean latency. Synthetic performance does not establish accuracy on real field books.

Run `python -m eval.harness --dry-run` to verify data loading and see the unmeasured table. Live evaluation is pending because no API key is available. No live calls have been made, and no model selection, accuracy, or latency result is available. See [evaluation instructions](eval/README.md).

## Trust and limits

The 1:5000 value is the configured default stated in the PRD. Its status as a regulatory standard, and any class-specific tolerances, remain unconfirmed; reports must not claim statutory compliance until verified. See [geodesy sources](docs/GEODESY-SOURCES.md).

Traverse cannot confirm registration, ownership, overlaps, or authenticity. A country-boundary plausibility check is not a cadastral check. Consult the State Surveyor-General's office for charting and registration.

## API and local data setup

The API uses Postgres as its production database and applies versioned SQL migrations at startup. Docker is not installed in the current build environment, so SQLite is used only for local tests and development through the same database adapter. `DATABASE_URL` must target Postgres in production. Private images use an S3-compatible object-storage adapter in production and local filesystem storage in development/tests. Auth uses Argon2 password hashes and signed HS256 session tokens; login attempts are rate-limited. Session secrets and provider credentials are never returned in API responses.

Copy `.env.example` to `.env`, then start local development with `uvicorn --env-file .env api.main:create_app --factory`. `APP_ENV=development` and the explicit `TRAVERSE_ENV=development` activate the scripted development fixture; the UI displays a persistent **Development fixture: not a real model result** banner. Production refuses to start with `TRAVERSE_ENV=development` and refuses injected fixture clients. Without `FIREWORKS_API_KEY`, production health reports model access unavailable and extraction returns a specific 503 error; it does not generate placeholder results. Never set the development flag in a production build.

The API includes signup/login, health, job creation/listing, signed image upload, SSE extraction progress, job review, field confirmation, engine compute, correction, PDF/CSV export, job deletion, and account/data deletion. See [API implementation](api/main.py) and [Postgres migration](api/migrations/0001_initial.sql).

## Web app and verification

The Next.js app uses a paper/ink visual system, survey-orange action accent, muted pass/fail colors, accessible contrast, keyboard-operable review, and phone-first layouts. Run its Playwright suite with `cd web; npm test`; 40 screen/state captures at phone and laptop sizes, plus a phone scan-view capture, are stored in `web/screenshots/phone/` and `web/screenshots/laptop/`. Contact sheets reviewed for the Phase 5 gate are in `web/screenshots/review/`.

No live Fireworks call has been made. Model selection, real-model accuracy and latency remain unmeasured pending an API key. Hand-solved traverse fixtures and real sample-page evaluation remain pending user-supplied material.
