"""Official double-duty: exact verdicts across competitions, refusals."""

from datetime import date

from seasonline.errors import InputError
from seasonline.officials_double import DutySlot, double_duty_lines
from tests.factories import refused


def _duty(official: int, competition: str, on: date,
          role: str = "referee") -> DutySlot:
    return DutySlot(duty_official_id=official, duty_competition=competition,
                    duty_on=on, duty_role=role)


DUTIES = ( _duty(1, "Premier", date(2026, 9, 12)),
    _duty(1, "Cup", date(2026, 9, 12), "assistant-1"), _duty(1, "Premier", date(2026, 9, 19)),
    _duty(2, "Premier", date(2026, 9, 12)), _duty(2, "Premier", date(2026, 9, 13)),
    _duty(3, "Cup", date(2026, 9, 12)), _duty(3, "Cup", date(2026, 9, 26)),
)


def test_double_duty_verdicts_exact() -> None:
    double_lines = double_duty_lines(DUTIES)
    assert [(double_row.double_official_id, double_row.double_duties,
             double_row.double_competitions, double_row.double_same_day,
             double_row.double_cross_competition_days, double_row.double_rest_breaches,
             double_row.double_busiest_week.isoformat(),
             double_row.double_busiest_week_duties, double_row.double_verdict)
            for double_row in double_lines] == [
        (1, 3, ("Cup", "Premier"), 1, 1, 1, "2026-09-07", 2, "overloaded"),
        (2, 2, ("Premier",), 0, 0, 1, "2026-09-07", 2, "stretched"),
        (3, 2, ("Cup",), 0, 0, 0, "2026-09-07", 1, "clear")]


def test_double_duty_week_cap_and_rest_bounds() -> None:
    capped = double_duty_lines(DUTIES, max_per_week=2)
    assert capped[1].double_verdict == "stretched"  # at cap, plus breach
    relaxed = double_duty_lines(DUTIES, min_rest_days=0)
    assert relaxed[1].double_rest_breaches == 0
    assert relaxed[1].double_verdict == "clear"


def test_double_duty_refusals() -> None:
    with refused("duty_slots_empty", InputError):
        double_duty_lines(())
    with refused("duty_official", InputError):
        double_duty_lines((_duty(0, "Cup", date(2026, 9, 12)),))
    with refused("duty_competition", InputError):
        double_duty_lines((_duty(1, " ", date(2026, 9, 12)),))
    with refused("duty_role", InputError):
        double_duty_lines((_duty(1, "Cup", date(2026, 9, 12), ""),))
    with refused("duty_duplicate", InputError):
        double_duty_lines((*DUTIES, _duty(3, "Cup", date(2026, 9, 12))))
    with refused("duty_rest_minimum", InputError):
        double_duty_lines(DUTIES, min_rest_days=15)
    with refused("duty_week_cap", InputError):
        double_duty_lines(DUTIES, max_per_week=0)


def test_duty_week_lines_exact() -> None:
    from seasonline.officials_double import duty_week_lines

    duty_lines = duty_week_lines(DUTIES)
    assert [(duty_row.dutyweek_official_id, duty_row.dutyweek_week_start.isoformat(),
             duty_row.dutyweek_duties, duty_row.dutyweek_competitions,
             duty_row.dutyweek_same_day, duty_row.dutyweek_verdict)
            for duty_row in duty_lines] == [ (1, "2026-09-07", 2, ("Cup", "Premier"), 1, "busy"),
        (2, "2026-09-07", 2, ("Premier",), 0, "clear"), (3, "2026-09-07", 1, ("Cup",), 0, "clear"),
        (1, "2026-09-14", 1, ("Premier",), 0, "clear"), (3, "2026-09-21", 1, ("Cup",), 0, "clear")]
    capped = duty_week_lines(DUTIES, max_per_week=2)
    assert capped[0].dutyweek_verdict == "at_cap"
    overloaded = duty_week_lines(DUTIES, max_per_week=1)
    assert overloaded[0].dutyweek_verdict == "overloaded"
    with refused("duty_week_cap", InputError):
        duty_week_lines(DUTIES, max_per_week=15)


def test_duty_summary_exact() -> None:
    from seasonline.officials_double import duty_summary

    summary = duty_summary(DUTIES)
    assert (summary.dutysummary_officials, summary.dutysummary_duties,
            summary.dutysummary_competitions, summary.dutysummary_overloaded,
            summary.dutysummary_stretched, summary.dutysummary_same_day,
            summary.dutysummary_cross_days, summary.dutysummary_rest_breaches,
            summary.dutysummary_worst_official_id, summary.dutysummary_verdict) == (
        3, 7, ("Cup", "Premier"), 1, 1, 1, 1, 2, 1, "overloaded")


def test_role_load_lines_exact() -> None:
    from seasonline.officials_double import role_load_lines

    role_lines = role_load_lines(DUTIES)
    assert [(role_row.roleload_role, role_row.roleload_duties,
             role_row.roleload_officials, role_row.roleload_competitions,
             role_row.roleload_same_day, role_row.roleload_share_basis_points,
             role_row.roleload_verdict) for role_row in role_lines] == [
        ("referee", 6, 3, ("Cup", "Premier"), 0, 8_571, "concentrated"),
        ("assistant-1", 1, 1, ("Cup",), 0, 1_428, "narrow")]


def test_official_rest_lines_exact() -> None:
    from seasonline.officials_double import official_rest_lines

    restline_lines = official_rest_lines(DUTIES)
    assert [(restline_row.restline_official_id, restline_row.restline_duties,
             restline_row.restline_minimum_gap_days, restline_row.restline_mean_gap_basis_points,
             restline_row.restline_breaches, restline_row.restline_cross_competition_breaches,
             restline_row.restline_verdict) for restline_row in
            restline_lines] == [ (1, 3, 0, 5_000, 1, 1, "squeezed"),
        (2, 2, 1, 1_428, 1, 0, "tight"), (3, 2, 14, 20_000, 0, 0, "rested")]
    restline_single = official_rest_lines( (_duty(9, "Premier", date(2026, 10, 3)),))
    assert (restline_single[0].restline_minimum_gap_days,
            restline_single[0].restline_mean_gap_basis_points,
            restline_single[0].restline_verdict) == (0, 0, "rested")
    with refused("restline_minimum", InputError):
        official_rest_lines(DUTIES, min_rest_days=15)
