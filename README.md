# Traverse

Traverse reads survey field books and plans, extracts closed bearing-and-distance traverses, computes them with a deterministic geodesy engine, and reports verification findings.

**Current status:** Phase 1 geodesy engine is complete. Phase 2 has a synthetic image evaluation harness; live model accuracy and latency have not been measured. API and web application remain later phases.

## Repository layout

- `engine/`: deterministic traverse calculations and CRS plausibility checks
- `api/`: planned FastAPI application and persistence
- `web/`: planned Next.js and TypeScript interface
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

## Measured engine checks

The deterministic seeded-error tests used 12 distance-slip cases and 12 bearing-slip cases across two analytically closed traverse shapes. The true leg ranked first in 10/12 cases and in the top three in 12/12 for each slip type. These are small synthetic engine checks, not extraction accuracy or field performance measurements. Pytest reports the measured rates when run with `-s`.

The hand-solved fixture test is pending user-provided cases. Until then, engine checks use analytical cases only.

## Extraction evaluation status

The evaluation harness includes nine explicitly synthetic raster pages: three analytically specified traverse tables rendered in clean, rotated/noisy, and low-contrast variants. It compares exact bearing text and distances within 0.001 m, reports wrong predicted field values, per-call failures, and mean latency. Synthetic performance does not establish accuracy on real field books.

Run `python -m eval.harness --dry-run` to verify data loading and see the unmeasured table. To measure candidates, add `FIREWORKS_API_KEY` to the ignored local `.env` file and run `python -m eval.harness`. The key is never included in output. Candidate model selection is pending measured evaluation; no accuracy or latency result is currently available. See [evaluation instructions](eval/README.md).

## Trust and limits

The 1:5000 value is the configured default stated in the PRD. Its status as a regulatory standard, and any class-specific tolerances, remain unconfirmed; reports must not claim statutory compliance until verified. See [geodesy sources](docs/GEODESY-SOURCES.md).

Traverse cannot confirm registration, ownership, overlaps, or authenticity. A country-boundary plausibility check is not a cadastral check. Consult the State Surveyor-General's office for charting and registration.

Further setup, model, evaluation, API, deployment, privacy, and report documentation will be added as those phases pass their gates.
