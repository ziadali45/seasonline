"""Working-day, refund, hearing-panel and plea tests with exact outcomes."""

from datetime import date as calendar_date

import pytest as _pytest

from seasonline.discipline_appeals import (
    HearingAssessment,
    PanelMember,
    PleaOutcome,
    RefundDecision,
    appeal_deadline,
    appeal_refund,
    assess_hearing,
    plea_discount,
)
from seasonline.errors import InputError as AppealRefused

FRIDAY = calendar_date(2026, 9, 4)
MONDAY = calendar_date(2026, 9, 7)


@_pytest.mark.parametrize("decided,working_days,holidays,expected", [
    (FRIDAY, 1, frozenset(), MONDAY),
    (FRIDAY, 5, frozenset(), calendar_date(2026, 9, 11)),
    (FRIDAY, 1, frozenset({MONDAY}), calendar_date(2026, 9, 8)),
    (FRIDAY, 5, frozenset({MONDAY, calendar_date(2026, 9, 8)}), calendar_date(2026, 9, 15)),
    (calendar_date(2026, 9, 5), 1, frozenset(), MONDAY),
    (MONDAY, 1, frozenset(), calendar_date(2026, 9, 8)),
    (FRIDAY, 1, frozenset({calendar_date(2026, 9, 5)}), MONDAY),
    (calendar_date(2026, 9, 2), 3, frozenset(), MONDAY),
    (FRIDAY, 10, frozenset(), calendar_date(2026, 9, 18))])
def test_appeal_deadline_skips_weekends_and_holidays(
        decided: calendar_date, working_days: int, holidays: frozenset[calendar_date],
        expected: calendar_date) -> None:
    assert appeal_deadline(decided, working_days, holidays) == expected


@_pytest.mark.parametrize("working_days", [0, 31, -2])
def test_appeal_deadline_refuses_day_count_out_of_range(working_days: int) -> None:
    with _pytest.raises(AppealRefused, match="invalid_appeal_days"):
        appeal_deadline(FRIDAY, working_days)


@_pytest.mark.parametrize("outcome,expected", [
    ("upheld", RefundDecision("upheld", 10_001, 10_001, 0, 10_000)),
    ("partially_upheld",
     RefundDecision("partially_upheld", 10_001, 5_000, 5_001, 5_000)),
    ("withdrawn_before_hearing",
     RefundDecision("withdrawn_before_hearing", 10_001, 7_500, 2_501, 7_500)),
    ("withdrawn_after_hearing",
     RefundDecision("withdrawn_after_hearing", 10_001, 2_500, 7_501, 2_500)),
    ("dismissed", RefundDecision("dismissed", 10_001, 0, 10_001, 0))])
def test_appeal_refund_by_outcome_floors_odd_cent(
        outcome: str, expected: RefundDecision) -> None:
    decision = appeal_refund(10_001, outcome)
    assert decision == expected
    assert decision.refund_cents + decision.retained_cents == 10_001


def test_appeal_refund_zero_fee() -> None:
    assert appeal_refund(0, "upheld") == RefundDecision("upheld", 0, 0, 0, 10_000)


def test_appeal_refund_refuses_negative_fee() -> None:
    with _pytest.raises(AppealRefused, match="invalid_appeal_fee"):
        appeal_refund(-1, "upheld")


def test_appeal_refund_refuses_unknown_outcome() -> None:
    with _pytest.raises(AppealRefused, match="unknown_appeal_outcome"):
        appeal_refund(5_000, "won")


CHARGE = calendar_date(2026, 9, 1)
PARTIES = ("Rovers", "United")
CLEAN_PANEL = (PanelMember("Ada Chair", "League", True),
               PanelMember("Ben Neutral", "", False),
               PanelMember("Cid Observer", "Referees Association", False))


def test_assess_hearing_accepts_clean_panel_at_minimum_notice() -> None:
    result = assess_hearing(CHARGE, calendar_date(2026, 9, 8), CLEAN_PANEL, PARTIES)
    assert result == HearingAssessment(True, 7, 3, ())


def test_assess_hearing_flags_short_notice() -> None:
    result = assess_hearing(CHARGE, calendar_date(2026, 9, 7), CLEAN_PANEL, PARTIES)
    assert result.issues == ("notice_short:6<7",)
    assert result.ok is False


def test_assess_hearing_flags_wrong_panel_size() -> None:
    result = assess_hearing(CHARGE, calendar_date(2026, 9, 20), CLEAN_PANEL[:2], PARTIES)
    assert result.issues == ("panel_size:2!=3",)
    assert result.panel_size == 2


@_pytest.mark.parametrize("panel,issue", [
    ((PanelMember("Ada", "League", False), PanelMember("Ben", "", False),
      PanelMember("Cid", "", False)), "chair_count:0!=1"),
    ((PanelMember("Ada", "League", True), PanelMember("Ben", "", True),
      PanelMember("Cid", "", False)), "chair_count:2!=1"),
    ((PanelMember("Ada", "League", True), PanelMember("ada", "", False),
      PanelMember("Cid", "", False)), "duplicate_panel_member:ada"),
    ((PanelMember("Ada", "League", True), PanelMember(" ", "", False),
      PanelMember("Cid", "", False)), "blank_panel_member:1"),
    ((PanelMember("Ada", "League", True), PanelMember("Ben", "rovers", False),
      PanelMember("Cid", "", False)), "conflicted_panel_member:Ben:rovers")])
def test_assess_hearing_panel_defects(panel: tuple[PanelMember, ...],
                                      issue: str) -> None:
    result = assess_hearing(CHARGE, calendar_date(2026, 9, 20), panel, PARTIES)
    assert result.issues == (issue,)


def test_assess_hearing_lists_defects_in_fixed_order() -> None:
    panel = (PanelMember("Ada", "United", False), PanelMember("Ada", "", False))
    result = assess_hearing(CHARGE, calendar_date(2026, 9, 3), panel, PARTIES)
    assert result.issues == ("notice_short:2<7", "panel_size:2!=3",
                             "duplicate_panel_member:ada", "chair_count:0!=1",
                             "conflicted_panel_member:Ada:United")
    assert result.notice_days == 2


def test_assess_hearing_five_member_panel_with_longer_notice() -> None:
    panel = (*CLEAN_PANEL, PanelMember("Dee Fourth", "", False),
             PanelMember("Eli Fifth", "League", False))
    result = assess_hearing(CHARGE, calendar_date(2026, 9, 15), panel, PARTIES,
                            min_notice_days=14, required_panel_size=5)
    assert result == HearingAssessment(True, 14, 5, ())


def test_assess_hearing_refuses_hearing_before_charge() -> None:
    with _pytest.raises(AppealRefused, match="invalid_hearing_date"):
        assess_hearing(CHARGE, calendar_date(2026, 8, 31), CLEAN_PANEL, PARTIES)


@_pytest.mark.parametrize("required", [1, 2, 4, 11])
def test_assess_hearing_refuses_even_or_tiny_panel_rule(required: int) -> None:
    with _pytest.raises(AppealRefused, match="invalid_panel_size_rule"):
        assess_hearing(CHARGE, calendar_date(2026, 9, 20), CLEAN_PANEL, PARTIES,
                       required_panel_size=required)


def test_assess_hearing_refuses_notice_rule_out_of_range() -> None:
    with _pytest.raises(AppealRefused, match="invalid_notice_days"):
        assess_hearing(CHARGE, calendar_date(2026, 9, 21), CLEAN_PANEL, PARTIES,
                       min_notice_days=61)


@_pytest.mark.parametrize("fine,matches,stage,expected", [
    (10_000, 3, "at_charge", PleaOutcome("at_charge", 3_000, 7_000, 2)),
    (10_000, 3, "before_hearing",
     PleaOutcome("before_hearing", 2_000, 8_000, 2)),
    (10_000, 3, "at_hearing", PleaOutcome("at_hearing", 1_000, 9_000, 3)),
    (10_000, 3, "after_evidence",
     PleaOutcome("after_evidence", 0, 10_000, 3)),
    (10_000, 2, "at_charge", PleaOutcome("at_charge", 3_000, 7_000, 2)),
    (9_999, 6, "at_charge", PleaOutcome("at_charge", 3_000, 6_999, 5)),
    (5_000, 0, "before_hearing",
     PleaOutcome("before_hearing", 2_000, 4_000, 0)),
    (0, 38, "at_charge", PleaOutcome("at_charge", 3_000, 0, 37))])
def test_plea_discount_tiers_and_match_credit(
        fine: int, matches: int, stage: str, expected: PleaOutcome) -> None:
    assert plea_discount(fine, matches, stage) == expected


@_pytest.mark.parametrize("fine,matches,stage,code", [
    (-1, 3, "at_charge", "invalid_fine_amount"),
    (10_000, 39, "at_charge", "invalid_match_ban"),
    (10_000, -1, "at_charge", "invalid_match_ban"),
    (10_000, 3, "on_the_bus", "unknown_plea_stage")])
def test_plea_discount_refuses_bad_inputs(
        fine: int, matches: int, stage: str, code: str) -> None:
    with _pytest.raises(AppealRefused, match=code):
        plea_discount(fine, matches, stage)
