"""Run every hand-solved JSON traverse fixture and report each case."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

from engine.geodesy import Leg, compute_traverse, parse_bearing

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures"
ABS_TOL = 1e-8
REL_TOL = 1e-10


def compare(actual: Any, expected: Any, path: str = "expected") -> list[str]:
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            return [f"{path}: expected keys {sorted(expected)}, got {actual!r}"]
        return [
            problem
            for key in expected
            for problem in compare(actual[key], expected[key], f"{path}.{key}")
        ]
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if isinstance(actual, (int, float)) and math.isclose(
            float(actual), float(expected), rel_tol=REL_TOL, abs_tol=ABS_TOL
        ):
            return []
        return [f"{path}: expected {expected!r}, got {actual!r}"]
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return [f"{path}: expected {len(expected)} entries, got {actual!r}"]
        return [
            problem
            for index, (got, want) in enumerate(zip(actual, expected))
            for problem in compare(got, want, f"{path}[{index}]")
        ]
    if actual != expected:
        return [f"{path}: expected {expected!r}, got {actual!r}"]
    return []


def run_case(path: Path) -> list[str]:
    record = json.loads(path.read_text(encoding="utf-8-sig"))
    case_id = record.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id must be a non-empty string")
    legs = [Leg(parse_bearing(row["bearing_dms"]), row["distance_m"]) for row in record["legs"]]
    result = compute_traverse(legs)
    actual = {
        "misclosure_n_m": result.misclosure_n_m,
        "misclosure_e_m": result.misclosure_e_m,
        "linear_misclosure_m": result.linear_misclosure_m,
        "area_m2": result.area_m2,
        "adjusted_points_ne_m": [list(point) for point in result.adjusted_points_ne_m],
    }
    expected = record["expected"]
    if set(expected) != set(actual):
        raise ValueError(f"expected keys must be exactly {sorted(actual)}")
    return compare(actual, expected)


def main() -> int:
    fixtures = sorted(FIXTURE_DIR.glob("*.json"))
    if not fixtures:
        print("BLOCKED: no hand-solved fixture JSON files found in tests/fixtures/.")
        print("Add cases using the schema in tests/fixtures/README.md, then rerun this command.")
        return 2
    failed = 0
    for path in fixtures:
        try:
            problems = run_case(path)
        except Exception as exc:  # noqa: BLE001 - each malformed case must be reported
            problems = [f"fixture error: {type(exc).__name__}: {exc}"]
        if problems:
            failed += 1
            print(f"FAIL {path.name}")
            for problem in problems:
                print(f"  {problem}")
        else:
            print(f"PASS {path.name}")
    print(f"Fixture summary: {len(fixtures) - failed} passed, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
