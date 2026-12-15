# Traverse

Traverse reads survey field books and plans, extracts closed bearing-and-distance traverses, computes them with a deterministic geodesy engine, and reports verification findings.

Project status: Phase 0 scaffold in progress.

## Planned components

- `engine/`: pure geodesy calculations and tests
- `api/`: FastAPI application and persistence
- `web/`: Next.js and TypeScript interface
- `eval/`: extraction evaluation harness and synthetic samples
- `tests/fixtures/`: hand-verified, synthetic or consented traverse fixtures

## Trust and limits

Language models read images and write explanations. They do not compute or adjust numbers. Traverse cannot confirm registration, ownership, overlaps, or authenticity. Consult the State Surveyor-General's office for charting and registration.

## Development

Setup, test, evaluation, and deployment instructions will be completed as the phases pass their gates.
