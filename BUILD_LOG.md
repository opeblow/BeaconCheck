# Build log

## 2026-12-15 — Phase 0: Scaffold

Built the initial repository layout, README skeleton, environment example, ignore rules, pytest/Ruff configuration, CI workflow, and runnable empty-suite check.

Files: README.md, BUILD_LOG.md, .env.example, .gitignore, pyproject.toml, .github/workflows/ci.yml, tests/__init__.py, tests/test_scaffold.py; source PRD: Traverse engine PRD and system design.pdf.
Commit: c176c0fb801f69572eebdf35e281f635cbd9ed26


## 2026-12-15 - Phase 1: Geodesy engine

Built DMS whole-circle/quadrant parsing, leg components, closure and precision, Bowditch adjustment, coordinates, shoelace area, ranked distance/bearing slip candidates, common-slip tie-breaks, and EPSG/Nigeria-boundary plausibility checks. Added hand-computed analytical cases, property checks, seeded-error reporting, pending fixture marker, CRS/data provenance, and install/test/lint setup.

Measured seeded ranking: distance slips true leg first 10/12 and top three 12/12; bearing slips first 10/12 and top three 12/12. Test suite: 31 passed, 1 skipped (hand-solved fixtures pending). Ruff lint/format passed; editable install succeeded on Python 3.14. Python 3.11 CI has not run locally.

Files: engine/geodesy.py, engine/__init__.py, engine/data/nigeria_admin0.geojson, engine/data/README.md, tests/test_engine.py, tests/fixtures/README.md, pyproject.toml, .github/workflows/ci.yml, README.md, docs/GEODESY-SOURCES.md, .gitignore, api/.gitkeep, web/.gitkeep, eval/.gitkeep.

Open item: tolerance default remains the PRD's configurable 1:5000; statutory standard/class variations need confirmation before reports claim legal compliance.
Commit: 15d1689a839c6c5488aab4120f5893cf32f67740


## 2026-12-15 - Phase 2: Synthetic extraction evaluation harness (live model gate pending)

Built a Fireworks multimodal evaluation harness, strict JSON parsing, per-field exact/tolerance scoring, wrong-value and failure accounting, latency reporting, and nine generated synthetic table images with separate ground truth. Added mocked inference success/failure tests and run instructions. OpenCV was added for deterministic synthetic image rendering and planned scan preprocessing; its rationale is also in the implementation commit message.

Verification: editable install succeeded; Ruff lint/format passed; 40 tests passed and 1 hand-solved fixture test skipped. Dry-run loaded the synthetic set and printed all model metrics as not measured. No live Fireworks requests were made; model ranking and real-page accuracy remain unverified. Phase 2 gate is pending a local API key and measured evaluation. Seeded engine ranking remains distance first 10/12 and top three 12/12; bearing first 10/12 and top three 12/12.

Files: eval/README.md, eval/__init__.py, eval/generate_synthetic.py, eval/harness.py, eval/samples/*.png, eval/truth/*.json, tests/test_eval.py, README.md, pyproject.toml.
Implementation commit: b7f2025d5192aa68524588aed76c231164a7fe6b
