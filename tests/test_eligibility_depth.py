"""Squad depth and registration window risk."""

from seasonline.eligibility_depth import (
    position_group,
    registration_window_risk,
    squad_position_depth,
)
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_position_group_normalisation() -> None:
    assert position_group("GK") == "goalkeeper"
    assert position_group("Centre-Back") == "defender"
    assert position_group("striker") == "forward"
    assert position_group(None) == "unspecified"
    assert position_group("utility") == "unspecified"


def test_squad_position_depth_names_thin_groups() -> None:
    depth_positions = (["goalkeeper"] + ["defender"] * 5
                       + ["midfielder"] * 4 + ["forward"] * 2 + [None])
    depth_verdict = squad_position_depth(depth_positions)
    assert depth_verdict.depth_total == 13
    assert dict(depth_verdict.depth_counts)["unspecified"] == 1
    assert depth_verdict.depth_thin_groups == ("goalkeeper", "forward")
    assert depth_verdict.depth_blockers == (
        "thin_position_group:goalkeeper:1/2",
        "thin_position_group:forward:2/4")
    depth_custom = squad_position_depth(
        depth_positions, minimums={"goalkeeper": 1})
    assert depth_custom.depth_thin_groups == ()
    assert_refusals((
        ("depth_group", lambda: squad_position_depth([], minimums={"coach": 1})),
        ("depth_minimum", lambda: squad_position_depth(
            [], minimums={"forward": 31})),
    ), InputError)


def test_registration_window_risk_against_season_dates() -> None:
    window_verdict = registration_window_risk(
        ("2026-08-01", "2027-01-15", "2027-06-01", None),
        registration_closes_on="2026-09-01", season_ends_on="2027-05-31")
    assert window_verdict.window_expiring_before_close == 1
    assert window_verdict.window_expiring_before_end == 2
    assert window_verdict.window_share_before_end_bp == 6666
    assert window_verdict.window_blockers == (
        "expiring_before_season_end:2",
        "expiring_before_registration_close:1")
    assert_refusals((
        ("window_order", lambda: registration_window_risk(
            (), registration_closes_on="2027-06-01",
            season_ends_on="2027-05-31")),
    ), InputError)
