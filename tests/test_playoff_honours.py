"""Pure honours allocation: podium, blockers, ceremony timing."""

import random

from seasonline.playoff_honours import (
    SlotOutcome,
    allocate_honours,
    ceremony_blockers,
    trophy_name,
)
from tests.factories import refusal_batch


def _final(winner: int = 11) -> SlotOutcome:
    return SlotOutcome("final", "decided", 11, 22, winner,
                       home_seed=1, away_seed=3)


def _third(winner: int = 33) -> SlotOutcome:
    return SlotOutcome("third-place", "decided", 33, 44, winner,
                       home_seed=2, away_seed=4)


def test_podium_from_decided_final_and_third() -> None:
    verdict = allocate_honours("Championship", "complete", (_final(), _third()))
    assert verdict.ok and verdict.blocker_count() == 0
    assert [(p.place, p.team_id, p.seed, p.trophy)
            for p in verdict.placements] == [
        (1, 11, 1, "Championship Champions"),
        (2, 22, 3, "Championship Runners-up"),
        (3, 33, 2, "Championship Third place")]
    assert verdict.placement_for(2).team_id == 22
    assert verdict.placement_for(4) is None


def test_runner_up_is_the_final_loser_either_side() -> None:
    verdict = allocate_honours("Cup", "complete", (_final(winner=22),))
    assert [(p.place, p.team_id, p.seed) for p in verdict.placements] == [
        (1, 22, 3), (2, 11, 1)]


def test_blockers_accumulate_for_incomplete_bracket() -> None:
    open_final = SlotOutcome("final", "seeded", 11, 22, None)
    open_third = SlotOutcome("third-place", "scheduled", 33, 44, None)
    verdict = allocate_honours("Cup", "active", (open_final, open_third))
    assert verdict.blockers == ("bracket_not_complete:active",
                                "final_not_decided:seeded",
                                "third_place_not_decided:scheduled")
    assert verdict.placements == ()
    missing = allocate_honours("Cup", "complete", ())
    assert missing.blockers == ("final_missing",)


def test_ceremony_timing_and_phase_blockers() -> None:
    verdict = allocate_honours("Cup", "complete", (_final(),))
    assert ceremony_blockers(verdict, season_phase="awards",
                             held_on="2027-05-30",
                             final_on="2027-05-29") == ()
    assert ceremony_blockers(verdict, season_phase="active",
                             held_on="2027-05-28",
                             final_on="2027-05-29") == (
        "season_phase:active", "ceremony_before_final:2027-05-28<2027-05-29")


def test_honours_input_refusals() -> None:
    assert trophy_name(" Cup ", 1) == "Cup Champions"
    with refusal_batch("honours_input_refusals") as case:
        case('honours_place', lambda: trophy_name('Cup', 4))
        case("honours_bracket_name", lambda: trophy_name(" ", 1))
        case('honours_finals', lambda: allocate_honours('Cup', 'complete', (_final(), _final())))


def test_podium_teams_are_distinct_property() -> None:
    rng = random.Random(20261226)
    for _trial in range(60):
        teams = rng.sample(range(1, 500), 4)
        final = SlotOutcome("final", "decided", teams[0], teams[1],
                            rng.choice(teams[:2]))
        third = SlotOutcome("third-place", "decided", teams[2], teams[3],
                            rng.choice(teams[2:]))
        verdict = allocate_honours("League Cup", "complete", (final, third))
        placed = [p.team_id for p in verdict.placements]
        assert verdict.ok and len(placed) == len(set(placed)) == 3
        assert [p.place for p in verdict.placements] == [1, 2, 3]
