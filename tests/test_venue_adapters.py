"""Live venue adapters over stored fixtures."""

from __future__ import annotations

from seasonline import venue_adapters
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import record_result, refused


def test_pitch_plan_balances_wear(
        repo: Repository, setup: dict, fixture: dict) -> None:
    plan = venue_adapters.venue_pitch_plan(
        repo, int(setup["venue"]["id"]), week_start="2026-09-07",
        fixture_minutes=(120, 90), weekly_cap=2)
    assert plan["issues"] == []
    assert plan["pitches"] == [
        {"pitch": 1, "wear_minutes": 0, "matches_this_week": 0},
        {"pitch": 2, "wear_minutes": 0, "matches_this_week": 0}]
    assert plan["assignments"] == [
        {"fixture_index": 0, "pitch": 1, "minutes": 120},
        {"fixture_index": 1, "pitch": 2, "minutes": 90}]
    assert plan["resulting_wear"] == [[1, 120], [2, 90]]
    assert plan["wear_imbalance_minutes"] == 30


def test_pitch_plan_counts_played_wear(
        repo: Repository, setup: dict, fixture: dict) -> None:
    record_result(repo, fixture, 2, 1)
    plan = venue_adapters.venue_pitch_plan(
        repo, int(setup["venue"]["id"]), week_start="2026-09-07",
        fixture_minutes=(60,), weekly_cap=1)
    # Played occupancy is match 90 plus turnaround 30 on pitch one.
    assert plan["pitches"][0]["wear_minutes"] == 120
    assert plan["assignments"] == [
        {"fixture_index": 0, "pitch": 2, "minutes": 60}]
    assert plan["resulting_wear"] == [[1, 120], [2, 60]]
    with refused("insufficient_pitch_slots", exc=InputError):
        venue_adapters.venue_pitch_plan(
            repo, int(setup["venue"]["id"]), week_start="2026-09-07",
            fixture_minutes=(60, 60, 60), weekly_cap=1)
