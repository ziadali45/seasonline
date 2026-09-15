
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    booking_conflicts,
    cancel_booking,
    confirm_booking,
    make_fixture,
    refused,
    request_booking,
)


def test_request_confirm_cancel(repo: Repository, setup: dict) -> None:
    booking = request_booking(repo, setup, cost_cents=15000)
    assert booking["status"] == "requested"
    confirmed = confirm_booking(repo, booking)
    assert confirmed["status"] == "confirmed"
    cancelled = cancel_booking(repo, booking, "rain forecast")
    assert cancelled["status"] == "cancelled"
    # The pitch is free again after cancellation.
    again = request_booking(repo, setup)
    assert again["status"] == "requested"


def test_confirmed_booking_blocks_overlap_only(repo: Repository, setup: dict) -> None:
    first = request_booking(repo, setup)
    # A merely requested booking does not block a second request.
    second = request_booking(repo, setup, starts_at="11:00", ends_at="13:00")
    confirm_booking(repo, first)
    with refused("booking_conflict", message="pitch_booked:1:10:00-12:00"):
        confirm_booking(repo, second)
    # Adjacent window on the same pitch and same window on pitch 2 are free.
    assert request_booking(repo, setup, starts_at="12:00", ends_at="13:00")
    assert request_booking(repo, setup, pitch=2)


def test_fixture_blocks_booking_window(repo: Repository, setup: dict) -> None:
    hosted = make_fixture(repo, setup)  # 2026-09-05 15:00 + turnaround
    conflicts = booking_conflicts(repo, setup)
    assert conflicts == [f"pitch_hosts_fixture:1:{hosted['id']}:15:00"]
    assert booking_conflicts(repo, setup, starts_at="17:00") == []
    assert booking_conflicts(repo, setup, pitch=2, starts_at="15:00",
                      ends_at="17:00") == []


def test_booking_input_refusals(repo: Repository, setup: dict) -> None:
    with refused("booking_window", InputError):
        request_booking(repo, setup, starts_at="12:00", ends_at="12:00")
    conflicts = booking_conflicts(repo, setup, pitch=9, booked_on="2026-09-06",
                           starts_at="10:00", ends_at="12:00")
    assert conflicts == ["venue_pitch_missing:9/2"]


def test_late_fixture_blocks_next_day_booking(repo: Repository, setup: dict) -> None:
    hosted = make_fixture(repo, setup, kickoff_at="23:30")
    conflicts = booking_conflicts(repo, setup, booked_on="2026-09-06",
                                  starts_at="00:30", ends_at="02:00")
    assert conflicts == [f"pitch_hosts_fixture:1:{hosted['id']}:23:30"]
    assert booking_conflicts(repo, setup, booked_on="2026-09-06",
                             starts_at="01:30", ends_at="03:00") == []
