"""Incident severity trend board."""

from seasonline.errors import InputError
from seasonline.incident_trend import IncidentPeriod, trend_board
from tests.factories import refused


def test_trend_worsening_despite_fewer_minor() -> None:
    board = trend_board([
        IncidentPeriod("Sep", {"minor": 10, "serious": 0}, 20),
        IncidentPeriod("Oct", {"minor": 8, "serious": 0}, 20),
        IncidentPeriod("Nov", {"minor": 4, "serious": 2}, 20),
        IncidentPeriod("Dec", {"minor": 2, "critical": 1}, 20),
    ])
    assert board.trend_first_half_rate_bp == 4500
    assert board.trend_second_half_rate_bp == 10500
    assert board.trend_change_bp == 6000
    assert board.trend_verdict == "worsening"
    assert board.trend_weighted_total == 60


def test_trend_improving_and_stable() -> None:
    improving = trend_board([
        IncidentPeriod("Sep", {"serious": 2}, 10),
        IncidentPeriod("Oct", {"minor": 2}, 10),
    ])
    assert improving.trend_verdict == "improving"
    stable = trend_board([
        IncidentPeriod("Sep", {"minor": 5}, 10),
        IncidentPeriod("Oct", {"minor": 5}, 10),
    ])
    assert stable.trend_change_bp == 0
    assert stable.trend_verdict == "stable"


def test_trend_refusals() -> None:
    with refused("trend_too_few_periods", InputError):
        trend_board([IncidentPeriod("Sep", {"minor": 1}, 10)])
    with refused("trend_severity_unknown", InputError):
        trend_board([IncidentPeriod("Sep", {"grave": 1}, 10),
                     IncidentPeriod("Oct", {"minor": 1}, 10)])
    with refused("trend_fixtures_not_positive", InputError):
        trend_board([IncidentPeriod("Sep", {"minor": 1}, 0),
                     IncidentPeriod("Oct", {"minor": 1}, 10)])
