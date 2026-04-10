"""Pure team-sheet shape: parsing, formation arithmetic, blockers."""

import pytest

from seasonline.matchday_sheets import (
    SheetLimits,
    format_player_ids,
    formation_lines,
    parse_player_ids,
    validate_sheet_shape,
)
from tests.factories import refusal_batch

FULL = SheetLimits(min_starters=7, max_starters=11, max_bench=7)
ELEVEN = tuple(range(101, 112))


@pytest.mark.parametrize(("text", "expected"), [
    ("", ()), (None, ()), ("  ", ()), ("7", (7,)),
    ("11, 12,13", (11, 12, 13)), (" 42 , 43 ", (42, 43)),])
def test_parse_player_ids_accepts_canonical_lists(text, expected) -> None:
    assert parse_player_ids(text, field="starters") == expected


@pytest.mark.parametrize("bad", ["0", "-3", "abc", "1,,2", "1.5", "1, x"])
def test_parse_player_ids_refuses_non_ids(bad: str) -> None:
    with refusal_batch("parse_player_ids_refuses_non_ids") as case:
        case('sheet_starters_invalid', lambda: parse_player_ids(bad, field='starters'))


def test_format_player_ids_round_trips() -> None:
    for format_ids in [(5,), (9, 10, 11), tuple(range(201, 212))]:
        assert parse_player_ids(format_player_ids(format_ids),
                                field="substitutes") == format_ids
    assert format_player_ids(()) == ""


@pytest.mark.parametrize(("formation", "lines"), [
    ("4-4-2", (4, 4, 2)), ("3-5-2", (3, 5, 2)), ("4-2-3-1", (4, 2, 3, 1)),
    ("5-3-2", (5, 3, 2)), ("2-3-1", (2, 3, 1)),])
def test_formation_lines_parse(formation: str, lines: tuple) -> None:
    assert formation_lines(formation) == lines


@pytest.mark.parametrize("bad", ["442", "4-4-0", "4-4-7", "a-b-c", "1-1-1-1-1-1", ""])
def test_formation_lines_refuse_malformed(bad: str) -> None:
    with refusal_batch("formation_lines_refuse_malformed") as case:
        case('sheet_formation_invalid', lambda: formation_lines(bad))


def test_valid_full_sheet_has_no_blockers() -> None:
    shape = validate_sheet_shape(ELEVEN, (112, 113, 114), 105, "4-4-2", FULL)
    assert shape.ok is True
    assert shape.blockers == ()
    assert shape.squad_size == 14
    assert shape.formation == "4-4-2"


@pytest.mark.parametrize(("starters", "bench", "captain", "formation", "blockers"), [
    ((1, 2, 3), (), None, None, ("starters_short:3<7",)),
    (tuple(range(1, 13)), (), None, None, ("starters_over:12>11",)),
    (ELEVEN, tuple(range(201, 209)), None, None, ("bench_over:8>7",)),
    (ELEVEN, (105,), None, None, ("duplicate_player:105",)),
    ((1, 1, 2, 3, 4, 5, 6), (), None, None, ("duplicate_player:1",)),
    (ELEVEN, (), 999, None, ("captain_not_starting:999",)),
    (ELEVEN, (112,), 112, None, ("captain_not_starting:112",)),
    (ELEVEN, (), None, "3-4-3", ()),
    (ELEVEN, (), None, "4-4-3", ("formation_mismatch:4-4-3=12!=11",)),
    ((1, 2), (2, 3), 9, "4-4-2",
     ("starters_short:2<7", "duplicate_player:2",
      "captain_not_starting:9", "formation_mismatch:4-4-2=11!=2")),])
def test_sheet_shape_blockers_exact(starters, bench, captain, formation, blockers) -> None:
    shape = validate_sheet_shape(starters, bench, captain, formation, FULL)
    assert shape.blockers == blockers
    assert shape.ok is (not blockers)


def test_sheet_limits_must_be_sane() -> None:
    with refusal_batch("sheet_limits_must_be_sane") as case:
        case('sheet_limits_invalid',
             lambda: validate_sheet_shape(ELEVEN, (), None, None, SheetLimits(0, 11, 7)))
        case("sheet_limits_invalid", lambda: validate_sheet_shape(
            ELEVEN, (), None, None, SheetLimits(8, 7, 7)))
        case('sheet_limits_invalid',
             lambda: validate_sheet_shape(ELEVEN, (), None, None, SheetLimits(7, 11, -1)))


def test_small_sided_sheet_at_exact_limits() -> None:
    five_a_side = SheetLimits(min_starters=5, max_starters=5, max_bench=3)
    shape = validate_sheet_shape((31, 32, 33, 34, 35), (36, 37, 38),
                                 31, "2-2", five_a_side)
    assert shape.ok is True and shape.squad_size == 8


def _facts(player_id: int, **overrides) -> object:
    from seasonline.matchday_sheets import PlayerKickoffFacts

    base = {"player_id": player_id, "player_status": "active",
            "registration_status": "approved", "eligible_from": "2026-08-15",
            "eligible_until": None, "suspended_on": False,
            "clearance_valid": True}
    return PlayerKickoffFacts(**{**base, **overrides})


def test_lineup_all_clear_at_kickoff() -> None:
    from seasonline.matchday_sheets import lineup_eligibility

    lineup_verdict = lineup_eligibility((_facts(1), _facts(2), _facts(3)),
                                 "2026-09-05")
    assert lineup_verdict.ok is True
    assert lineup_verdict.eligible_ids == (1, 2, 3)
    assert lineup_verdict.blockers == ()


@pytest.mark.parametrize(("overrides", "code"), [
    ({"player_status": "retired"}, "player_not_active:retired"),
    ({"registration_status": "pending"}, "registration_not_approved:pending"),
    ({"registration_status": None}, "registration_not_approved:None"),
    ({"eligible_from": "2026-09-06"}, "eligibility_not_started:2026-09-06"),
    ({"eligible_until": "2026-09-04"}, "eligibility_lapsed:2026-09-04"),
    ({"suspended_on": True}, "suspended_on_fixture_date"),
    ({"clearance_valid": False}, "clearance_not_valid"),])
def test_lineup_blocker_per_defect(overrides, code: str) -> None:
    from seasonline.matchday_sheets import lineup_eligibility

    lineup_verdict = lineup_eligibility((_facts(7, **overrides),), "2026-09-05")
    assert lineup_verdict.ok is False
    assert lineup_verdict.eligible_ids == ()
    assert lineup_verdict.codes_for(7) == (code,)


def test_lineup_window_ends_are_inclusive() -> None:
    from seasonline.matchday_sheets import lineup_eligibility

    opening = _facts(11, eligible_from="2026-09-05")
    closing = _facts(12, eligible_until="2026-09-05")
    lineup_verdict = lineup_eligibility((opening, closing), "2026-09-05")
    assert lineup_verdict.eligible_ids == (11, 12)


def test_lineup_accumulates_every_blocker_in_order() -> None:
    from seasonline.matchday_sheets import lineup_eligibility

    banned = _facts(21, suspended_on=True, clearance_valid=False)
    pending = _facts(22, registration_status="pending")
    lineup_verdict = lineup_eligibility((banned, _facts(23), pending), "2026-09-05")
    assert lineup_verdict.eligible_ids == (23,)
    assert lineup_verdict.blockers == (
        (21, "suspended_on_fixture_date"), (21, "clearance_not_valid"),
        (22, "registration_not_approved:pending"))


def test_lineup_refuses_non_iso_fixture_date() -> None:
    from seasonline.matchday_sheets import lineup_eligibility

    with refusal_batch("lineup_refuses_non_iso_fixture_date") as case:
        case('sheet_fixture_date_invalid', lambda: lineup_eligibility((), '05/09/2026'))
