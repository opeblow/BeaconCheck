import math

import pytest
from pyproj import Transformer

from engine.geodesy import (
    Leg,
    check_coordinate_plausibility,
    compute_traverse,
    leg_components,
    parse_bearing,
    rank_blunder_candidates,
)


def test_bearing_parsing_whole_circle_and_quadrant_dms():
    assert parse_bearing("90°00'00\"") == pytest.approx(90.0)
    assert parse_bearing("N 45°30'00\" E") == pytest.approx(45.5)
    assert parse_bearing("S 30°15'00\" W") == pytest.approx(210.25)
    assert parse_bearing("N 0°00'00\" W") == pytest.approx(0.0)
    assert parse_bearing("N 90°00'00\" E") == pytest.approx(90.0)


def test_bearing_and_distance_constraints_are_rejected():
    with pytest.raises(ValueError):
        parse_bearing("N 90°00'01\" E")
    with pytest.raises(ValueError):
        parse_bearing("90°60'00\"")
    with pytest.raises(ValueError):
        parse_bearing("361°00'00\"")
    with pytest.raises(ValueError):
        Leg(bearing_deg=0.0, distance_m=0.0)


def test_cardinal_components_use_northing_and_easting_convention():
    assert leg_components(0.0, 12.0) == pytest.approx((12.0, 0.0))
    assert leg_components(90.0, 12.0) == pytest.approx((0.0, 12.0))
    assert leg_components(180.0, 12.0) == pytest.approx((-12.0, 0.0))
    assert leg_components(270.0, 12.0) == pytest.approx((0.0, -12.0))


def test_closed_square_has_zero_misclosure_and_known_area():
    legs = [Leg(b, 100.0) for b in (0.0, 90.0, 180.0, 270.0)]
    result = compute_traverse(legs)
    assert result.misclosure_n_m == pytest.approx(0.0, abs=1e-10)
    assert result.misclosure_e_m == pytest.approx(0.0, abs=1e-10)
    assert result.linear_misclosure_m == pytest.approx(0.0, abs=1e-10)
    assert result.precision_denominator == math.inf
    assert result.passes_tolerance
    assert result.area_m2 == pytest.approx(10_000.0)
    expected = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0), (0.0, 0.0)]
    for actual_point, expected_point in zip(result.adjusted_points_ne_m, expected):
        assert actual_point == pytest.approx(expected_point)


def test_rectangle_bowditch_adjustment_and_area_match_hand_calculation():
    legs = [Leg(b, d) for b, d in ((0.0, 100.0), (90.0, 100.0), (180.0, 99.0), (270.0, 101.0))]
    result = compute_traverse(legs)
    assert result.misclosure_n_m == pytest.approx(1.0)
    assert result.misclosure_e_m == pytest.approx(-1.0)
    assert result.linear_misclosure_m == pytest.approx(math.sqrt(2.0))
    assert result.precision_denominator == pytest.approx(400.0 / math.sqrt(2.0))
    assert result.passes_tolerance is False
    expected = [(0.0, 0.0), (99.75, 0.25), (99.5, 100.5), (0.2525, 100.7475), (0.0, 0.0)]
    for actual_point, expected_point in zip(result.adjusted_points_ne_m, expected):
        assert actual_point == pytest.approx(expected_point)
    assert result.area_m2 == pytest.approx(9_999.5)


def test_regular_hexagon_area_is_analytically_known():
    result = compute_traverse([Leg(b, 10.0) for b in (0, 60, 120, 180, 240, 300)])
    assert result.linear_misclosure_m == pytest.approx(0.0, abs=1e-10)
    assert result.area_m2 == pytest.approx(150.0 * math.sqrt(3.0))


def test_rotation_and_translation_preserve_closure_length_and_area():
    legs = [Leg(b, d) for b, d in ((0.0, 100.0), (90.0, 100.0), (180.0, 99.0), (270.0, 101.0))]
    original = compute_traverse(legs, start_northing_m=50.0, start_easting_m=-20.0)
    rotated = compute_traverse(
        [Leg((leg.bearing_deg + 37.0) % 360.0, leg.distance_m) for leg in legs],
        start_northing_m=-900.0,
        start_easting_m=1200.0,
    )
    assert rotated.linear_misclosure_m == pytest.approx(original.linear_misclosure_m)
    assert rotated.precision_denominator == pytest.approx(original.precision_denominator)
    assert rotated.area_m2 == pytest.approx(original.area_m2)


@pytest.mark.parametrize("slipped_index", range(3))
def test_distance_slip_ranks_true_leg_first(slipped_index):
    legs = [Leg(b, 100.0) for b in (0.0, 120.0, 240.0)]
    legs[slipped_index] = Leg(legs[slipped_index].bearing_deg, 103.0)
    result = rank_blunder_candidates(legs)
    assert result.single_leg_explanation_found
    assert result.candidates[0].leg_index == slipped_index


@pytest.mark.parametrize("slipped_index", range(3))
def test_bearing_slip_ranks_true_leg_first(slipped_index):
    legs = [Leg(b, 100.0) for b in (0.0, 120.0, 240.0)]
    legs[slipped_index] = Leg((legs[slipped_index].bearing_deg + 1.0) % 360.0, 100.0)
    result = rank_blunder_candidates(legs)
    assert result.single_leg_explanation_found
    assert result.candidates[0].leg_index == slipped_index


def test_two_leg_error_reports_no_single_leg_explanation():
    legs = [Leg(0.0, 110.0), Leg(120.0, 107.0), Leg(240.0, 100.0)]
    result = rank_blunder_candidates(legs)
    assert not result.single_leg_explanation_found


def test_hand_verified_fixture_cases_match_expected_outputs():
    from pathlib import Path

    from scripts.check_fixtures import run_case

    fixtures = sorted((Path(__file__).resolve().parent / "fixtures").glob("*.json"))
    if not fixtures:
        pytest.skip("Awaiting hand-solved traverses in tests/fixtures/")
    for path in fixtures:
        problems = run_case(path)
        assert not problems, f"{path.name}: {problems}"


@pytest.mark.parametrize(
    ("code", "expected_name"),
    [
        (26331, "Minna / UTM zone 31N"),
        (26332, "Minna / UTM zone 32N"),
        (26391, "Minna / Nigeria West Belt"),
        (26392, "Minna / Nigeria Mid Belt"),
        (26393, "Minna / Nigeria East Belt"),
    ],
)
def test_supported_minna_epsg_codes_are_resolved_by_pyproj_registry(code, expected_name):
    from engine.geodesy import resolve_epsg

    assert resolve_epsg(code).name == expected_name


def test_unknown_epsg_code_is_rejected():
    from engine.geodesy import resolve_epsg

    with pytest.raises(ValueError):
        resolve_epsg(999999)


def test_seeded_error_ranking_rates_are_reported():
    short_bearing = math.degrees(math.atan2(-400.0, -300.0)) % 360.0
    pythagorean = [Leg(0.0, 300.0), Leg(90.0, 400.0), Leg(short_bearing, 500.0)]
    bearing_3_4 = math.degrees(math.atan2(4.0, 3.0))
    bearing_5_minus_12 = math.degrees(math.atan2(-12.0, 5.0)) % 360.0
    non_right_triangle = [
        Leg(bearing_3_4, 5.0),
        Leg(bearing_5_minus_12, 13.0),
        Leg(135.0, math.sqrt(128.0)),
    ]
    base_traverses = [
        (traverse, 3.0)
        for traverse in (
            pythagorean,
            [Leg((x.bearing_deg + 28.0) % 360.0, x.distance_m) for x in pythagorean],
        )
    ] + [
        (traverse, 0.3)
        for traverse in (
            non_right_triangle,
            [Leg((x.bearing_deg + 28.0) % 360.0, x.distance_m) for x in non_right_triangle],
        )
    ]
    results = {"distance": [], "bearing": []}
    for kind in ("distance", "bearing"):
        for template, distance_slip in base_traverses:
            for slipped_index in range(len(template)):
                legs = list(template)
                leg = legs[slipped_index]
                if kind == "distance":
                    legs[slipped_index] = Leg(leg.bearing_deg, leg.distance_m + distance_slip)
                else:
                    legs[slipped_index] = Leg(leg.bearing_deg + 1.0, leg.distance_m)
                ranking = rank_blunder_candidates(legs)
                ordered_legs = list(dict.fromkeys(c.leg_index for c in ranking.candidates))
                results[kind].append(
                    (ordered_legs.index(slipped_index) + 1, ranking.single_leg_explanation_found)
                )
    for kind, trials in results.items():
        first = sum(rank == 1 for rank, _ in trials)
        top_three = sum(rank <= 3 for rank, _ in trials)
        print(
            f"seeded {kind} slips: true leg first {first}/{len(trials)}, top three {top_three}/{len(trials)}"
        )
        assert all(found for _, found in trials)


@pytest.mark.parametrize("rotation_deg", [0.0, 17.0, 89.0, 181.0, 271.0])
def test_rectangle_rotation_property_preserves_area_and_closure(rotation_deg):
    legs = [Leg(b, d) for b, d in ((0.0, 100.0), (90.0, 100.0), (180.0, 99.0), (270.0, 101.0))]
    base = compute_traverse(legs)
    changed = compute_traverse(
        [Leg((leg.bearing_deg + rotation_deg) % 360, leg.distance_m) for leg in legs]
    )
    assert changed.linear_misclosure_m == pytest.approx(base.linear_misclosure_m)
    assert changed.area_m2 == pytest.approx(base.area_m2)


def test_near_ties_prefer_uncertain_candidate_with_common_digit_transposition():
    legs = [Leg(b, d) for b, d in ((0.0, 132.0), (90.0, 100.0), (180.0, 123.0), (270.0, 100.0))]
    ranking = rank_blunder_candidates(legs, uncertain_leg_indices={2})
    first = ranking.candidates[0]
    assert first.leg_index == 2
    assert first.correction_type == "distance"
    assert first.matches_common_booking_slip
    assert first.residual_after_correction_m == pytest.approx(0.0, abs=1e-10)


def test_coordinate_plausibility_transforms_into_nigeria_and_checks_country_boundary():
    forward = Transformer.from_crs(4326, 26392, always_xy=True)
    easting, northing = forward.transform(7.5, 9.0)
    result = check_coordinate_plausibility(easting, northing, 26392)
    assert result.inside_nigeria
    assert result.within_crs_area_of_use
    assert result.longitude_deg == pytest.approx(7.5, abs=1e-5)
    assert result.latitude_deg == pytest.approx(9.0, abs=1e-5)


def test_coordinate_outside_nigeria_is_reported_as_inconsistent_not_accusatory():
    forward = Transformer.from_crs(4326, 26392, always_xy=True)
    easting, northing = forward.transform(-1.0, 8.0)
    result = check_coordinate_plausibility(easting, northing, 26392)
    assert not result.inside_nigeria
    assert "inconsistent with the stated system" in result.finding
    assert "fraud" not in result.finding.lower()
    assert "fake" not in result.finding.lower()


def test_bearing_slip_tie_break_recognizes_reversed_bearing_and_wrong_quadrant():
    from engine.geodesy import _matches_common_bearing_slip

    assert _matches_common_bearing_slip(20.0, 200.0)
    assert _matches_common_bearing_slip(20.0, 160.0)
    assert _matches_common_bearing_slip(20.0, 340.0)
    assert not _matches_common_bearing_slip(20.0, 145.0)
