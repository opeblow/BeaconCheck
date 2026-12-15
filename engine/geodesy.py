"""Pure deterministic geodesy for closed bearing-and-distance traverses."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Literal

import numpy as np
from pyproj import CRS, Transformer

ENGINE_VERSION = "0.1.0"
SUPPORTED_MINNA_EPSG = frozenset({26331, 26332, 26391, 26392, 26393})
_ZERO_RELATIVE_TOLERANCE = 1e-12
_NEAR_TIE_METRES = 1e-3
_DMS = re.compile(
    r"^\s*(?:(?P<q1>[NS])\s*)?(?P<deg>\d{1,3})\s*(?:°|d)\s*"
    r"(?P<minute>\d{1,2})\s*(?:['′]|m)\s*"
    r"(?P<second>\d{1,2}(?:\.\d+)?)\s*(?:[\"″]|s)?\s*(?P<q2>[EW])?\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Leg:
    """One horizontal leg, in metres and whole-circle degrees clockwise from north."""

    bearing_deg: float
    distance_m: float

    def __post_init__(self) -> None:
        b, d = float(self.bearing_deg), float(self.distance_m)
        if not math.isfinite(b) or not 0 <= b <= 360:
            raise ValueError("Bearing must be finite and between 0 and 360 degrees.")
        if not math.isfinite(d) or d <= 0:
            raise ValueError("Distance must be finite and greater than 0 metres.")
        object.__setattr__(self, "bearing_deg", b % 360.0)
        object.__setattr__(self, "distance_m", d)


@dataclass(frozen=True, slots=True)
class TraverseResult:
    """Closure, tolerance outcome, Bowditch-adjusted vertices and area."""

    misclosure_n_m: float
    misclosure_e_m: float
    linear_misclosure_m: float
    precision_denominator: float
    tolerance_denominator: float
    passes_tolerance: bool
    adjusted_points_ne_m: tuple[tuple[float, float], ...]
    area_m2: float
    total_length_m: float


@dataclass(frozen=True, slots=True)
class BlunderCandidate:
    """A proposed correction is the amount to subtract from the booked value."""

    leg_index: int
    correction_type: Literal["distance", "bearing"]
    residual_after_correction_m: float
    residual_precision_denominator: float
    distance_correction_m: float | None
    bearing_correction_deg: float | None
    matches_common_booking_slip: bool
    uncertain_leg: bool


@dataclass(frozen=True, slots=True)
class BlunderRanking:
    """Candidate ranking and whether its best residual meets the configured tolerance."""

    candidates: tuple[BlunderCandidate, ...]
    single_leg_explanation_found: bool
    best_residual_m: float
    tolerance_denominator: float


def parse_bearing(text: str) -> float:
    """Parse DMS whole-circle or quadrant notation into degrees clockwise from north."""
    if not isinstance(text, str):
        raise TypeError("Bearing must be provided as DMS text.")
    match = _DMS.fullmatch(text)
    if match is None:
        raise ValueError("Bearing must be DMS, optionally quadrant form such as N 12°30'00\" E.")
    deg, minute, second = int(match["deg"]), int(match["minute"]), float(match["second"])
    if minute >= 60 or second >= 60:
        raise ValueError("Bearing minutes and seconds must each be less than 60.")
    angle = deg + minute / 60.0 + second / 3600.0
    q1, q2 = match["q1"], match["q2"]
    if q1 is None and q2 is None:
        if angle > 360 or (deg == 360 and (minute != 0 or second != 0)):
            raise ValueError("Whole-circle bearing must be between 0 and 360 degrees.")
        return angle % 360.0
    if q1 is None or q2 is None:
        raise ValueError("Quadrant bearing needs both a starting and ending cardinal direction.")
    if angle > 90:
        raise ValueError("Quadrant angle must be between 0 and 90 degrees.")
    q1, q2 = q1.upper(), q2.upper()
    if q1 == "N" and q2 == "E":
        return angle
    if q1 == "S" and q2 == "E":
        return 180.0 - angle
    if q1 == "S" and q2 == "W":
        return 180.0 + angle
    if q1 == "N" and q2 == "W":
        return (360.0 - angle) % 360.0
    raise ValueError("Quadrant bearing must pair N/S with E/W.")


def leg_components(bearing_deg: float, distance_m: float) -> tuple[float, float]:
    """Return (northing, easting) components in metres."""
    leg = Leg(bearing_deg, distance_m)
    r = math.radians(leg.bearing_deg)
    dn, de = leg.distance_m * math.cos(r), leg.distance_m * math.sin(r)
    eps = _ZERO_RELATIVE_TOLERANCE * max(1.0, leg.distance_m)
    return (0.0 if abs(dn) <= eps else dn, 0.0 if abs(de) <= eps else de)


def _area(points: tuple[tuple[float, float], ...]) -> float:
    return abs(math.fsum(e * nn - ee * n for (n, e), (nn, ee) in pairwise(points))) / 2


def compute_traverse(
    legs: list[Leg] | tuple[Leg, ...],
    *,
    start_northing_m: float = 0.0,
    start_easting_m: float = 0.0,
    tolerance_denominator: float = 5000.0,
) -> TraverseResult:
    """Compute closure, precision, Bowditch adjustment, coordinates and shoelace area."""
    legs = tuple(legs)
    if len(legs) < 3:
        raise ValueError("A closed traverse requires at least three legs.")
    if not all(isinstance(x, Leg) for x in legs):
        raise TypeError("Every traverse leg must be a Leg.")
    if not math.isfinite(tolerance_denominator) or tolerance_denominator <= 0:
        raise ValueError("Tolerance denominator must be finite and greater than zero.")
    if not math.isfinite(start_northing_m) or not math.isfinite(start_easting_m):
        raise ValueError("Starting coordinates must be finite metres.")
    bearing = np.radians(np.asarray([x.bearing_deg for x in legs], dtype=np.float64))
    distance = np.asarray([x.distance_m for x in legs], dtype=np.float64)
    comp = np.column_stack((distance * np.cos(bearing), distance * np.sin(bearing)))
    comp[np.abs(comp) <= (_ZERO_RELATIVE_TOLERANCE * np.maximum(1.0, distance))[:, None]] = 0.0
    mn, me = (float(x) for x in np.sum(comp, axis=0))
    total = math.fsum(x.distance_m for x in legs)
    misclosure = math.hypot(mn, me)
    if misclosure <= _ZERO_RELATIVE_TOLERANCE * max(1.0, total):
        misclosure, precision = 0.0, math.inf
    else:
        precision = total / misclosure
    adjustment = -np.outer(distance / total, np.array([mn, me]))
    adjusted = comp + adjustment
    points = [(float(start_northing_m), float(start_easting_m))]
    n, e = points[0]
    for dn, de in adjusted:
        n, e = n + float(dn), e + float(de)
        points.append((n, e))
    points[-1] = points[0]
    vertices = tuple(points)
    return TraverseResult(
        mn,
        me,
        misclosure,
        precision,
        float(tolerance_denominator),
        precision >= tolerance_denominator,
        vertices,
        _area(vertices),
        total,
    )


def _angle_gap(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _matches_common_bearing_slip(observed: float, corrected: float) -> bool:
    """Recognize reversed bearings and the other quadrant encodings of one line."""
    if math.isclose(_angle_gap(observed, corrected), 180.0, abs_tol=1e-6):
        return True
    half_turn = observed % 180.0
    quadrant_angle = half_turn if half_turn <= 90.0 else 180.0 - half_turn
    equivalent_quadrants = (
        quadrant_angle,
        180.0 - quadrant_angle,
        180.0 + quadrant_angle,
        360.0 - quadrant_angle,
    )
    return any(
        _angle_gap(observed, candidate) > 1e-6
        and math.isclose(_angle_gap(corrected, candidate), 0.0, abs_tol=1e-6)
        for candidate in equivalent_quadrants
    )


def _distance_typo(original: float, corrected: float) -> bool:
    if corrected > 0 and (
        math.isclose(original, corrected * 10) or math.isclose(corrected, original * 10)
    ):
        return True
    a, b = f"{original:.6f}".rstrip("0").rstrip("."), f"{corrected:.6f}".rstrip("0").rstrip(".")
    return len(a) == len(b) and any(
        a[:i] + a[j] + a[i + 1 : j] + a[i] + a[j + 1 :] == b
        for i in range(len(a))
        for j in range(i + 1, len(a))
    )


def rank_blunder_candidates(
    legs: list[Leg] | tuple[Leg, ...],
    *,
    uncertain_leg_indices: set[int] | frozenset[int] = frozenset(),
    tolerance_denominator: float = 5000.0,
) -> BlunderRanking:
    """Rank single-leg slips by residual closure; do not claim a fit outside tolerance."""
    legs = tuple(legs)
    if len(legs) < 3 or not all(isinstance(x, Leg) for x in legs):
        raise ValueError("Blunder ranking requires at least three valid traverse legs.")
    if not math.isfinite(tolerance_denominator) or tolerance_denominator <= 0:
        raise ValueError("Tolerance denominator must be finite and greater than zero.")
    comp = [leg_components(x.bearing_deg, x.distance_m) for x in legs]
    mn, me = math.fsum(x[0] for x in comp), math.fsum(x[1] for x in comp)
    total = math.fsum(x.distance_m for x in legs)
    candidates = []
    for i, leg in enumerate(legs):
        t = math.radians(leg.bearing_deg)
        un, ue = math.cos(t), math.sin(t)
        pn, pe = -ue, un
        ds = mn * un + me * ue
        dr = abs(mn * pn + me * pe)
        corrected_distance = leg.distance_m - ds
        candidates.append(
            BlunderCandidate(
                i,
                "distance",
                dr,
                math.inf if dr == 0 else total / dr,
                ds,
                None,
                _distance_typo(leg.distance_m, corrected_distance),
                i in uncertain_leg_indices,
            )
        )
        bs = math.degrees((mn * pn + me * pe) / leg.distance_m)
        br = abs(mn * un + me * ue)
        corrected_bearing = (leg.bearing_deg - bs) % 360
        common = _matches_common_bearing_slip(leg.bearing_deg, corrected_bearing)
        candidates.append(
            BlunderCandidate(
                i,
                "bearing",
                br,
                math.inf if br == 0 else total / br,
                None,
                bs,
                common,
                i in uncertain_leg_indices,
            )
        )
    best = min(x.residual_after_correction_m for x in candidates)
    near, farther = [], []
    for candidate in candidates:
        (
            near if candidate.residual_after_correction_m <= best + _NEAR_TIE_METRES else farther
        ).append(candidate)
    near.sort(
        key=lambda x: (
            not x.matches_common_booking_slip,
            not x.uncertain_leg,
            x.residual_after_correction_m,
            x.leg_index,
            x.correction_type,
        )
    )
    farther.sort(
        key=lambda x: (
            x.residual_after_correction_m,
            not x.matches_common_booking_slip,
            not x.uncertain_leg,
            x.leg_index,
            x.correction_type,
        )
    )
    return BlunderRanking(
        tuple(near + farther),
        best <= total / tolerance_denominator,
        best,
        float(tolerance_denominator),
    )


@dataclass(frozen=True, slots=True)
class CoordinatePlausibility:
    """Transformed location and country/CRS area-of-use checks."""

    inside_nigeria: bool
    within_crs_area_of_use: bool
    longitude_deg: float
    latitude_deg: float
    finding: str


@lru_cache(maxsize=1)
def _nigeria_polygon_rings() -> tuple[tuple[tuple[float, float], ...], ...]:
    data_path = Path(__file__).with_name("data") / "nigeria_admin0.geojson"
    with data_path.open(encoding="utf-8") as source:
        geojson = json.load(source)
    geometries = [feature["geometry"] for feature in geojson["features"]]
    rings = []
    for geometry in geometries:
        polygons = (
            geometry["coordinates"]
            if geometry["type"] == "MultiPolygon"
            else [geometry["coordinates"]]
        )
        for polygon in polygons:
            rings.append(tuple(tuple((float(x), float(y)) for x, y in ring) for ring in polygon))
    if not rings:
        raise ValueError("Nigeria boundary dataset contains no polygon rings.")
    return tuple(rings)


def _ring_contains(ring: tuple[tuple[float, float], ...], x: float, y: float) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
        if (
            abs(cross) <= 1e-10
            and min(x1, x2) - 1e-10 <= x <= max(x1, x2) + 1e-10
            and min(y1, y2) - 1e-10 <= y <= max(y1, y2) + 1e-10
        ):
            return True
        if (y1 > y) != (y2 > y):
            crossing_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < crossing_x:
                inside = not inside
    return inside


def _inside_nigeria(longitude: float, latitude: float) -> bool:
    for polygon in _nigeria_polygon_rings():
        if _ring_contains(polygon[0], longitude, latitude) and not any(
            _ring_contains(hole, longitude, latitude) for hole in polygon[1:]
        ):
            return True
    return False


def check_coordinate_plausibility(
    easting_m: float, northing_m: float, epsg_code: int
) -> CoordinatePlausibility:
    """Transform projected coordinates and compare Nigeria boundary and CRS area of use.

    The country polygon is geoBoundaries/GRID3 Nigeria ADM0 (2022), not a cadastral
    boundary. A negative finding means only that the coordinates are inconsistent with
    the stated system; it does not establish ownership, fraud, or authenticity.
    """
    crs = resolve_epsg(epsg_code)
    if epsg_code not in SUPPORTED_MINNA_EPSG:
        raise ValueError(f"EPSG:{epsg_code} is not a supported Minna coordinate system.")
    easting, northing = float(easting_m), float(northing_m)
    if not math.isfinite(easting) or not math.isfinite(northing):
        raise ValueError("Projected coordinates must be finite metres.")
    longitude, latitude = Transformer.from_crs(crs, 4326, always_xy=True).transform(
        easting, northing
    )
    if not math.isfinite(longitude) or not math.isfinite(latitude):
        raise ValueError("Coordinate transformation returned a non-finite location.")
    inside = _inside_nigeria(longitude, latitude)
    area = crs.area_of_use
    within_area = (
        area is not None
        and area.west <= longitude <= area.east
        and area.south <= latitude <= area.north
    )
    finding = (
        "Coordinates are consistent with Nigeria and the stated CRS area of use."
        if inside and within_area
        else "Coordinates are inconsistent with the stated system."
    )
    return CoordinatePlausibility(
        inside, bool(within_area), float(longitude), float(latitude), finding
    )


def resolve_epsg(code: int) -> CRS:
    """Resolve an EPSG identifier using pyproj's installed EPSG registry database."""
    if isinstance(code, bool) or not isinstance(code, int) or code <= 0:
        raise ValueError("EPSG code must be a positive integer.")
    try:
        return CRS.from_epsg(code)
    except Exception as exc:
        raise ValueError(f"EPSG:{code} is not present in the available registry database.") from exc
