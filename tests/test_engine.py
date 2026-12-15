import math

import pytest

from engine.geodesy import (
    Leg,
    compute_traverse,
    leg_components,
    parse_bearing,
    rank_blunder_candidates,
)


def test_bearing_parsing_whole_circle_and_quadrant_dms():
    assert parse_bearing('90°00\'00"') == pytest.approx(90.0)
    assert parse_bearing('N 45°30\'00" E') == pytest.approx(45.5)
    assert parse_bearing('S 30°15\'00" W') == pytest.approx(210.25)
    assert parse_bearing('N 0°00\'00" W') == pytest.approx(0.0)


def test_bearing_and_distance_constraints_are_rejected():
    with pytest.raises(ValueError):
        parse_bearing('N 90°00\'00" E')
    with pytest.raises(ValueError):
        parse_bearing('90°60\'00"')
    with pytest.raises(ValueError):
        parse_bearing('361°00\'00"')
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
    assert result.adjusted_points_ne_m == pytest.approx(
        [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0), (0.0, 0.0)]
    )


def test_rectangle_bowditch_adjustment_and_area_match_hand_calculation():
    legs = [Leg(b, d) for b, d in ((0.0, 100.0), (90.0, 100.0), (180.0, 99.0), (270.0, 101.0))]
    result = compute_traverse(legs)
    assert result.misclosure_n_m == pytest.approx(1.0)
    assert result.misclosure_e_m == pytest.approx(-1.0)
    assert result.linear_misclosure_m == pytest.approx(math.sqrt(2.0))
    assert result.precision_denominator == pytest.approx(400.0 / math.sqrt(2.0))
    assert result.passes_tolerance is False
    assert result.adjusted_points_ne_m == pytest.approx(
        [
            (0.0, 0.0),
            (99.75, 0.25),
            (99.5, 100.5),
            (0.2525, 100.7475),
            (0.0, 0.0),
        ]
    )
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


@pytest.mark.parametrize('slipped_index', range(3))
def test_distance_slip_ranks_true_leg_first(slipped_index):
    legs = [Leg(b, 100.0) for b in (0.0, 120.0, 240.0)]
    legs[slipped_index] = Leg(legs[slipped_index].bearing_deg, 103.0)
    result = rank_blunder_candidates(legs)
    assert result.single_leg_explanation_found
    assert result.candidates[0].leg_index == slipped_index


@pytest.mark.parametrize('slipped_index', range(3))
def test_bearing_slip_ranks_true_leg_first(slipped_index):
    legs = [Leg(b, 100.0) for b in (0.0, 120.0, 240.0)]
    legs[slipped_index] = Leg((legs[slipped_index].bearing_deg + 2.0) % 360.0, 100.0)
    result = rank_blunder_candidates(legs)
    assert result.single_leg_explanation_found
    assert result.candidates[0].leg_index == slipped_index


def test_two_leg_error_reports_no_single_leg_explanation():
    legs = [Leg(0.0, 110.0), Leg(120.0, 107.0), Leg(240.0, 100.0)]
    result = rank_blunder_candidates(legs)
    assert not result.single_leg_explanation_found


def test_hand_verified_fixture_cases_pending_user_supplied_fixtures():
    pytest.skip('Awaiting user hand-solved traverses in tests/fixtures/')

@pytest.mark.parametrize(
    ('code', 'expected_name'),
    [
        (26331, 'Minna / UTM zone 31N'),
        (26332, 'Minna / UTM zone 32N'),
        (26391, 'Minna / Nigeria West Belt'),
        (26392, 'Minna / Nigeria Mid Belt'),
        (26393, 'Minna / Nigeria East Belt'),
    ],
)
def test_supported_minna_epsg_codes_are_resolved_by_pyproj_registry(code, expected_name):
    from engine.geodesy import resolve_epsg

    assert resolve_epsg(code).name == expected_name


def test_unknown_epsg_code_is_rejected():
    from engine.geodesy import resolve_epsg

    with pytest.raises(ValueError):
        resolve_epsg(999999)
