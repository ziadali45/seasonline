"""Transfer window calendar, extension and free-agent tests."""

import random
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.window_planning import (
    TransferWindow,
    deadline_extension,
    free_agent_eligibility,
    window_calendar,
)
from tests.factories import assert_refusals

SUMMER = TransferWindow("Summer", date(2026, 7, 1), date(2026, 9, 1))
WINTER = TransferWindow("Winter", date(2027, 1, 1), date(2027, 1, 31))


def test_window_calendar_exact_states() -> None:
    inside = window_calendar([WINTER, SUMMER], as_of=date(2026, 9, 1))
    assert inside.calendar_open_name == "Summer"
    assert inside.calendar_lines[0].window_line_days_remaining == 1
    assert inside.calendar_next_opening == date(2027, 1, 1)
    assert inside.calendar_days_to_next_opening == 122
    between = window_calendar([SUMMER, WINTER], as_of=date(2026, 10, 15))
    assert [line.window_line_status for line in between.calendar_lines] == [
        "closed", "upcoming"]
    assert between.calendar_open_name is None
    assert between.calendar_lines[1].window_line_days_until_open == 78
    after = window_calendar([SUMMER, WINTER], as_of=date(2027, 3, 1))
    assert after.calendar_next_opening is None


def test_deadline_extension_exact_verdicts() -> None:
    on_time = deadline_extension(SUMMER, submitted_on=date(2026, 9, 1))
    assert (on_time.deadline_status, on_time.deadline_days_late) == (
        "in_window", 0)
    extended = deadline_extension(
        SUMMER, submitted_on=date(2026, 9, 3), deal_sheet_on=date(2026, 9, 1))
    assert extended.deadline_status == "extension_granted"
    assert extended.deadline_effective_close == date(2026, 9, 3)
    late = deadline_extension(
        SUMMER, submitted_on=date(2026, 9, 5), deal_sheet_on=date(2026, 8, 30),
        extension_days=2)
    assert (late.deadline_status, late.deadline_days_late) == ("late", 2)
    no_sheet = deadline_extension(SUMMER, submitted_on=date(2026, 9, 2))
    assert (no_sheet.deadline_status, no_sheet.deadline_days_late) == ("late", 1)
    sheet_late = deadline_extension(
        SUMMER, submitted_on=date(2026, 9, 2), deal_sheet_on=date(2026, 9, 2))
    assert sheet_late.deadline_status == "late"


def test_free_agent_exact_blockers() -> None:
    close = date(2026, 9, 1)
    eligible = free_agent_eligibility(
        released_on=date(2026, 8, 20), window_closes_on=close,
        as_of=date(2026, 10, 1))
    assert eligible.free_agent_eligible is True
    assert eligible.free_agent_days_since_release == 42
    contracted = free_agent_eligibility(
        released_on=None, window_closes_on=close, as_of=date(2026, 10, 1))
    assert contracted.free_agent_blockers == ("still_under_contract",)
    released_late = free_agent_eligibility(
        released_on=date(2026, 9, 15), window_closes_on=close,
        as_of=date(2026, 10, 1), registered_elsewhere=True)
    assert released_late.free_agent_blockers == (
        "released_after_close:2026-09-15", "registered_elsewhere")
    inside = free_agent_eligibility(
        released_on=None, window_closes_on=close, as_of=date(2026, 8, 15))
    assert inside.free_agent_eligible is True


def test_window_refusals() -> None:
    window_cases = (
        ("window_calendar_empty", lambda: window_calendar(
            [], as_of=date(2026, 8, 1))),
        ("window_name", lambda: window_calendar(
            [SUMMER._replace(transfer_window_name=" ")], as_of=date(2026, 8, 2))),
        ("window_span", lambda: window_calendar(
            [SUMMER._replace(window_closes_on=date(2026, 6, 1))],
            as_of=date(2026, 8, 4))),
        ("window_duplicate", lambda: window_calendar(
            [SUMMER, SUMMER], as_of=date(2026, 8, 3))),
        ("window_overlap", lambda: window_calendar(
            [SUMMER, TransferWindow("Extra", date(2026, 8, 15),
                                    date(2026, 10, 1))],
            as_of=date(2026, 8, 5))),
        ("window_extension_days", lambda: deadline_extension(
            SUMMER, submitted_on=date(2026, 8, 1), extension_days=15)),
        ("window_submitted_before_open", lambda: deadline_extension(
            SUMMER, submitted_on=date(2026, 6, 30))),
        ("window_deal_sheet_before_open", lambda: deadline_extension(
            SUMMER, submitted_on=date(2026, 9, 2),
            deal_sheet_on=date(2026, 6, 30))),
        ("free_agent_release_future", lambda: free_agent_eligibility(
            released_on=date(2026, 10, 2), window_closes_on=date(2026, 9, 1),
            as_of=date(2026, 10, 1))),
    )
    assert_refusals(window_cases, InputError)


def test_window_property_one_open_at_most() -> None:
    rng = random.Random(111001)
    for window_trial in range(100):
        reading = date(2026, 1, 1) + timedelta(days=rng.randint(0, 540))
        judged = window_calendar([SUMMER, WINTER], as_of=reading)
        open_lines = [line for line in judged.calendar_lines
                      if line.window_line_status == "open"]
        assert len(open_lines) <= 1
        assert (judged.calendar_open_name is None) == (not open_lines)
        assert window_trial >= 0


def test_season_transfer_window_board(repo, setup) -> None:
    from seasonline.transfer_adapters import season_transfer_window

    board = season_transfer_window(repo, int(setup["season"]["id"]),
                                   as_of="2026-08-15")
    assert board["open_window"] == "Registration"
    assert board["next_opening"] == "2027-01-01"
    assert [row["status"] for row in board["windows"]] == ["open", "upcoming"]
    closed = season_transfer_window(repo, int(setup["season"]["id"]),
                                    as_of="2026-11-02")
    assert closed["open_window"] is None


def test_player_free_agent_check_board(repo, setup) -> None:
    from seasonline.transfer_adapters import player_free_agent_check
    from tests.factories import ACTOR, AT, make_player

    free_player = make_player(repo, "Free Agent", date_of_birth="2004-03-10")
    released_payload = {"player_id": free_player["id"],
                        "team_id": setup["teams"][0]["id"],
                        "season_id": setup["season"]["id"],
                        "registered_on": "2026-08-01",
                        "eligible_until": "2026-09-15"}
    repo.create("registration", released_payload, actor=ACTOR, at=AT,
                status="released")
    board = player_free_agent_check(
        repo, int(free_player["id"]), season_id=int(setup["season"]["id"]),
        as_of=date(2026, 11, 1).isoformat())
    assert board["eligible"] is True
    assert board["released_on"] == "2026-09-15"
    assert board["days_since_release"] == 47


def test_transfer_window_cli_verbs(capsys, demo_db: str) -> None:
    from tests.factories import cli_json

    payload = cli_json(capsys, demo_db, "season", "transfer-window",
                       "--season-id", "1", "--as-of", "2026-08-15")
    assert payload["windows"]
    check = cli_json(capsys, demo_db, "player", "free-agent-check",
                     "--player-id", "1", "--season-id", "1",
                     "--as-of", "2026-11-03")
    assert check["player_id"] == 1
