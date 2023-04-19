import pytest

from seasonline import domain_bookings
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_fixture


def _request(repo: Repository, setup: dict, **overrides: object) -> dict:
    args: dict = {
        "venue_id": int(setup["venue"]["id"]), "booked_on": "2026-09-06",
        "starts_at": "10:00", "ends_at": "12:00", "actor": ACTOR, "at": AT,
        "pitch": 1, "purpose": "training",
    }
    args.update(overrides)
    return domain_bookings.request_booking(repo, **args)


def test_request_confirm_cancel(repo: Repository) -> None:
    setup = league_setup(repo)
    booking = _request(repo, setup, cost_cents=15000)
    assert booking["status"] == "requested"
    confirmed = domain_bookings.confirm_booking(
        repo, int(booking["id"]), actor=ACTOR, at=AT
    )
    assert confirmed["status"] == "confirmed"
    cancelled = domain_bookings.cancel_booking(
        repo, int(booking["id"]), actor=ACTOR, at=AT, reason="rain forecast"
    )
    assert cancelled["status"] == "cancelled"
    # The pitch is free again after cancellation.
    again = _request(repo, setup)
    assert again["status"] == "requested"


def test_confirmed_booking_blocks_overlap_only(repo: Repository) -> None:
    setup = league_setup(repo)
    first = _request(repo, setup)
    # A merely requested booking does not block a second request.
    second = _request(repo, setup, starts_at="11:00", ends_at="13:00")
    domain_bookings.confirm_booking(repo, int(first["id"]), actor=ACTOR, at=AT)
    with pytest.raises(RefusalError) as caught:
        domain_bookings.confirm_booking(
            repo, int(second["id"]), actor=ACTOR, at=AT
        )
    assert caught.value.code == "booking_conflict"
    assert "booked 10:00-12:00" in caught.value.message
    # Adjacent window on the same pitch and same window on pitch 2 are free.
    assert _request(repo, setup, starts_at="12:00", ends_at="13:00")
    assert _request(repo, setup, pitch=2)


def test_fixture_blocks_booking_window(repo: Repository) -> None:
    setup = league_setup(repo)
    make_fixture(repo, setup)  # 2026-09-05 15:00, 90 min + 30 turnaround
    conflicts = domain_bookings.booking_conflicts(
        repo, venue_id=int(setup["venue"]["id"]), pitch=1,
        booked_on="2026-09-05", starts_at="16:30", ends_at="18:00",
    )
    assert conflicts == ["pitch 1 hosts Alpha v Beta at 15:00"]
    assert domain_bookings.booking_conflicts(
        repo, venue_id=int(setup["venue"]["id"]), pitch=1,
        booked_on="2026-09-05", starts_at="17:00", ends_at="18:00",
    ) == []
    assert domain_bookings.booking_conflicts(
        repo, venue_id=int(setup["venue"]["id"]), pitch=2,
        booked_on="2026-09-05", starts_at="15:00", ends_at="17:00",
    ) == []


def test_booking_input_refusals(repo: Repository) -> None:
    setup = league_setup(repo)
    with pytest.raises(InputError) as caught:
        _request(repo, setup, starts_at="12:00", ends_at="12:00")
    assert caught.value.code == "booking_window"
    conflicts = domain_bookings.booking_conflicts(
        repo, venue_id=int(setup["venue"]["id"]), pitch=9,
        booked_on="2026-09-06", starts_at="10:00", ends_at="12:00",
    )
    assert conflicts == ["venue has 2 pitches, pitch 9 does not exist"]
