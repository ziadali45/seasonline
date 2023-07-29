"""Boundary tests for registration phases, transfer verdicts, deadlines."""

from datetime import date as day

import pytest as pt

from seasonline.eligibility_windows import (
    DeadlineStatus,
    TransferRequest,
    TransferVerdict,
    WindowQuote,
    deadline_status,
    registration_quote,
    transfer_verdict,
)
from seasonline.errors import InputError as Refused

OPENS, CLOSES = day(2026, 7, 1), day(2026, 8, 15)


@pt.mark.parametrize("on,expected", [
    (day(2026, 6, 30), WindowQuote("before", 10_000, 1, 0, 46)),
    (day(2026, 7, 1), WindowQuote("open", 10_000, 0, 0, 45)),
    (day(2026, 8, 15), WindowQuote("open", 10_000, 0, 0, 0)),
    (day(2026, 8, 16), WindowQuote("grace", 12_500, 0, 1, -1)),
    (day(2026, 8, 18), WindowQuote("grace", 12_500, 0, 3, -3)),
    (day(2026, 8, 19), WindowQuote("grace", 15_000, 0, 4, -4)),
    (day(2026, 8, 22), WindowQuote("grace", 15_000, 0, 7, -7)),
    (day(2026, 8, 23), WindowQuote("grace", 20_000, 0, 8, -8)),
    (day(2026, 8, 29), WindowQuote("grace", 20_000, 0, 14, -14)),
    (day(2026, 8, 30), WindowQuote("closed", None, 0, 15, -15))])
def test_registration_quote_phases_and_fee_tiers(on: day, expected: WindowQuote) -> None:
    assert registration_quote(OPENS, CLOSES, 14, 10_000, on) == expected


def test_registration_grace_surcharge_rounds_up_to_cent() -> None:
    quote = registration_quote(OPENS, CLOSES, 14, 1_001, day(2026, 8, 16))
    assert quote.fee_cents == 1_252


def test_registration_without_grace_closes_next_day() -> None:
    quote = registration_quote(OPENS, CLOSES, 0, 10_000, day(2026, 8, 16))
    assert (quote.phase, quote.fee_cents, quote.days_late) == ("closed", None, 1)


@pt.mark.parametrize("opens,closes,grace,fee,code", [
    (CLOSES, OPENS, 14, 10_000, "invalid_registration_window"),
    (OPENS, CLOSES, 31, 10_000, "invalid_grace_days"),
    (OPENS, CLOSES, -1, 10_000, "invalid_grace_days"),
    (OPENS, CLOSES, 14, -1, "invalid_base_fee")])
def test_registration_quote_refuses_bad_window(
        opens: day, closes: day, grace: int, fee: int, code: str) -> None:
    with pt.raises(Refused, match=code):
        registration_quote(opens, closes, grace, fee, OPENS)


JAN_OPEN, JAN_CLOSE = day(2027, 1, 1), day(2027, 1, 31)
CONTRACTED = TransferRequest("Rovers", "United", 0, 0, True)


@pt.mark.parametrize("move,on,expected", [
    (CONTRACTED, day(2027, 1, 1), TransferVerdict(True, "open", False, ())),
    (CONTRACTED, day(2027, 1, 31), TransferVerdict(True, "open", False, ())),
    (CONTRACTED, day(2026, 12, 31),
     TransferVerdict(False, "before", False, ("window_before",))),
    (CONTRACTED, day(2027, 2, 1),
     TransferVerdict(False, "closed", False, ("window_closed",))),
    (TransferRequest("Rovers", "United", 3, 0, True), day(2027, 1, 15),
     TransferVerdict(True, "open", True, ())),
    (TransferRequest("", "United", 0, 0, False), day(2027, 1, 15),
     TransferVerdict(True, "open", False, ())),
    (TransferRequest(" Rovers ", "rovers", 0, 0, True), day(2027, 1, 15),
     TransferVerdict(False, "open", False, ("same_team",))),
    (TransferRequest("Rovers", "United", 0, 1, True), day(2027, 1, 15),
     TransferVerdict(False, "open", False, ("transfer_limit_reached",))),
    (TransferRequest("Rovers", "United", 0, 0, False), day(2027, 1, 15),
     TransferVerdict(False, "open", False, ("clearance_certificate_missing",)))])
def test_transfer_verdict_rules(move: TransferRequest, on: day,
                                expected: TransferVerdict) -> None:
    assert transfer_verdict(move, JAN_OPEN, JAN_CLOSE, on) == expected


def test_transfer_verdict_lists_all_reasons_in_order() -> None:
    request = TransferRequest("Rovers", "Rovers", 2, 2, False)
    verdict = transfer_verdict(request, JAN_OPEN, JAN_CLOSE, day(2027, 2, 2))
    assert verdict.eligible is False
    assert verdict.cup_tied is True
    assert verdict.reasons == ("window_closed", "same_team", "transfer_limit_reached",
                               "clearance_certificate_missing")


@pt.mark.parametrize("move,opens,closes,code", [
    (CONTRACTED, JAN_CLOSE, JAN_OPEN, "invalid_transfer_window"),
    (TransferRequest("Rovers", " ", 0, 0, True), JAN_OPEN, JAN_CLOSE,
     "invalid_destination_team"),
    (TransferRequest("Rovers", "United", -1, 0, True), JAN_OPEN, JAN_CLOSE,
     "invalid_cup_appearances"),
    (TransferRequest("Rovers", "United", 0, -1, True), JAN_OPEN, JAN_CLOSE,
     "invalid_transfer_count")])
def test_transfer_verdict_refuses_malformed_request(
        move: TransferRequest, opens: day, closes: day, code: str) -> None:
    with pt.raises(Refused) as caught:
        transfer_verdict(move, opens, closes, JAN_OPEN)
    assert caught.value.code == code


DEADLINE = day(2026, 8, 15)


@pt.mark.parametrize("as_of,warn,expected", [
    (day(2026, 8, 1), 7, DeadlineStatus("open", 14, DEADLINE, day(2026, 8, 1))),
    (day(2026, 8, 8), 7, DeadlineStatus("closing_soon", 7, DEADLINE, day(2026, 8, 8))),
    (day(2026, 8, 14), 7, DeadlineStatus("closing_soon", 1, DEADLINE, day(2026, 8, 14))),
    (day(2026, 8, 15), 7, DeadlineStatus("due_today", 0, DEADLINE, day(2026, 8, 15))),
    (day(2026, 8, 16), 7, DeadlineStatus("overdue", -1, DEADLINE, day(2026, 8, 16))),
    (day(2026, 8, 14), 0, DeadlineStatus("open", 1, DEADLINE, day(2026, 8, 14))),
    (day(2026, 6, 16), 60, DeadlineStatus("closing_soon", 60, DEADLINE, day(2026, 6, 16)))])
def test_deadline_status_countdown(as_of: day, warn: int,
                                   expected: DeadlineStatus) -> None:
    assert deadline_status(DEADLINE, as_of, warn) == expected


def test_deadline_status_default_warn_window_is_a_week() -> None:
    assert deadline_status(DEADLINE, day(2026, 8, 9)).status == "closing_soon"
    assert deadline_status(DEADLINE, day(2026, 8, 7)).status == "open"


@pt.mark.parametrize("warn", [61, -1])
def test_deadline_status_refuses_warn_out_of_range(warn: int) -> None:
    with pt.raises(Refused, match="invalid_warn_days"):
        deadline_status(DEADLINE, day(2026, 8, 1), warn)
