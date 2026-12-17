Add one UTF-8 JSON file per hand-solved case, for example `tests/fixtures/case-01.json`:

```json
{
  "case_id": "closed-square-01",
  "source": "hand calculation by fixture author",
  "legs": [
    {"bearing_dms": "0d00'00\"", "distance_m": 100.0},
    {"bearing_dms": "90d00'00\"", "distance_m": 100.0},
    {"bearing_dms": "180d00'00\"", "distance_m": 100.0},
    {"bearing_dms": "270d00'00\"", "distance_m": 100.0}
  ],
  "expected": {
    "misclosure_n_m": 0.0,
    "misclosure_e_m": 0.0,
    "linear_misclosure_m": 0.0,
    "area_m2": 10000.0,
    "adjusted_points_ne_m": [[0.0, 0.0], [100.0, 0.0], [100.0, 100.0], [0.0, 100.0], [0.0, 0.0]]
  }
}
```

`expected` must contain independently hand-computed values. `scripts/check_fixtures.py` runs every JSON file and reports each case. It compares values with a fixed 1e-8 absolute tolerance and 1e-10 relative tolerance. A failure is an engine bug: do not alter expected values to make the suite green. Run these fixtures before the general suite when files arrive.

Fixtures must be synthetic, hand-verified, or shared with consent. Do not add client plans, real plan numbers, names, or personal data. Analytical hand-solved baseline fixtures are included in this directory and verified by `scripts/check_fixtures.py` and `tests/test_engine.py`.
