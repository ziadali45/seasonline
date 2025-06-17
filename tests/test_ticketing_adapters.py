"""Live gate boards over a seeded season."""

from seasonline.repository import Repository
from seasonline.ticketing_adapters import (
    season_complimentary_audit,
    season_gate_capacity,
    season_gate_split,
    season_ticket_mix,
)
from tests.factories import ACTOR, AT, board_lines, make_fixture, record_result, refused


def _played_gate(repo: Repository, setup: dict) -> int:
    """One played Alpha fixture, 800 in a 1,000-capacity venue."""
    repo.update("venue", int(setup["venue"]["id"]),
                {"capacity": 1000, "floodlights": True}, actor=ACTOR, at=AT)
    gate_fixture = make_fixture(repo, setup)
    record_result(repo, gate_fixture, 2, 1, attendance=800)
    return int(setup["season"]["id"])


def test_gate_boards_over_seeded_season(repo: Repository, setup: dict) -> None:
    gate_season = _played_gate(repo, setup)
    cap_board = season_gate_capacity(repo, gate_season, as_of="2026-09-06",
                                     ticket_cents=1000)
    assert cap_board["gate_cents"] == 800000 and cap_board["over_capacity"] == 0
    assert board_lines(cap_board)[0]["fill_basis_points"] == 8000
    mix_board = season_ticket_mix(repo, gate_season, as_of="2026-09-06")
    assert mix_board["gate_cents"] == 768000 and mix_board["complimentary"] == 80
    split_board = season_gate_split(repo, gate_season, as_of="2026-09-06")
    assert split_board["home_cents"] == 480000
    assert split_board["away_cents"] == 240000 and split_board["levy_cents"] == 80000
    comp_board = season_complimentary_audit(repo, gate_season, as_of="2026-09-06",
                                            comp_per_fixture=80, comp_cap_bp=500)
    assert comp_board["over_cap"] == 1 and comp_board["excess_seats"] == 30


def test_gate_boards_refuse_empty_season(repo: Repository, setup: dict) -> None:
    with refused("gate_capacity_no_fixtures"):
        season_gate_capacity(repo, int(setup["season"]["id"]), as_of="2026-09-06")


def test_season_gate_boards_over_seeded_season(repo: Repository, setup: dict) -> None:
    from seasonline.ticketing_adapters import (
        season_gate_concentration,
        season_gate_forecast,
        season_turnstile_variance,
    )

    gate_season = _played_gate(repo, setup)
    turn_board = season_turnstile_variance(repo, gate_season, as_of="2026-09-06")
    assert turn_board["shortfalls"] == 0
    assert board_lines(turn_board)[0]["variance"] == 50
    conc_board = season_gate_concentration(repo, gate_season, as_of="2026-09-06")
    assert conc_board["gate_cents"] == 800000 and conc_board["dominant"] == 1
    fcst_board = season_gate_forecast(repo, gate_season, as_of="2026-09-06",
                                      min_played=1)
    assert board_lines(fcst_board)[0]["median_attendance"] == 800
    assert fcst_board["forecast_cents"] == 0


def test_gate_boards_echo_declared_model(repo: Repository, setup: dict) -> None:
    gate_season = _played_gate(repo, setup)
    cap_board = season_gate_capacity(repo, gate_season, as_of="2026-09-06",
                                     ticket_cents=1500, sellout_bp=8000)
    assert cap_board["ticket_cents"] == 1500 and cap_board["sellout_bp"] == 8000
    assert cap_board["gate_cents"] == 1200000
    assert board_lines(cap_board)[0]["verdict"] == "sellout"
    mix_board = season_ticket_mix(repo, gate_season, as_of="2026-09-06",
                                  adult_bp=10000, concession_bp=0)
    assert mix_board["complimentary"] == 0
    assert board_lines(mix_board)[0]["yield_cents"] == 1200


def test_gate_board_refusal_codes(repo: Repository, setup: dict) -> None:
    from seasonline.ticketing_adapters import (
        season_gate_concentration,
        season_gate_forecast,
        season_turnstile_variance,
    )

    gate_season = int(setup["season"]["id"])
    with refused("ticket_mix_no_fixtures"):
        season_ticket_mix(repo, gate_season, as_of="2026-09-06")
    with refused("gate_split_no_fixtures"):
        season_gate_split(repo, gate_season, as_of="2026-09-06")
    with refused("complimentary_no_fixtures"):
        season_complimentary_audit(repo, gate_season, as_of="2026-09-06")
    with refused("turnstile_no_fixtures"):
        season_turnstile_variance(repo, gate_season, as_of="2026-09-06")
    with refused("gate_concentration_no_fixtures"):
        season_gate_concentration(repo, gate_season, as_of="2026-09-06")
    with refused("gate_forecast_no_fixtures"):
        season_gate_forecast(repo, gate_season, as_of="2026-09-06")


def test_gate_split_totals_reconcile(repo: Repository, setup: dict) -> None:
    gate_season = _played_gate(repo, setup)
    split_board = season_gate_split(repo, gate_season, as_of="2026-09-06",
                                    ticket_cents=733, home_bp=5555,
                                    away_bp=3333, levy_bp=1112)
    split_total = (int(split_board["home_cents"]) + int(split_board["away_cents"])
                   + int(split_board["levy_cents"]))
    assert split_total == split_board["gate_cents"] == 586400
    assert board_lines(split_board)[0]["home"] == setup["teams"][0]["name"]
