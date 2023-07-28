"""Exact-value tests for age bands, roster audit, clearances and bans."""

from datetime import date as _cal_date

import pytest

from seasonline.eligibility_rules import (
    AgeBand,
    AgeVerdict,
    BanInterval,
    Clearance,
    RosterPlayer,
    RosterRules,
    age_on,
    audit_roster,
    check_age_band,
    clearance_coverage,
    suspension_status,
)
from seasonline.errors import InputError

SEASON_START = _cal_date(2026, 9, 1)
SEASON_END = _cal_date(2026, 9, 30)


@pytest.mark.parametrize("born,on,expected", [
    (_cal_date(2012, 3, 5), _cal_date(2026, 3, 4), 13),
    (_cal_date(2012, 3, 5), _cal_date(2026, 3, 5), 14),
    (_cal_date(2012, 2, 29), _cal_date(2025, 2, 28), 12),
    (_cal_date(2012, 2, 29), _cal_date(2025, 3, 1), 13),
    (_cal_date(2026, 9, 1), _cal_date(2026, 9, 1), 0),
    (_cal_date(2000, 12, 31), _cal_date(2026, 1, 1), 25)])
def test_age_on_birthday_boundaries(born: _cal_date, on: _cal_date, expected: int) -> None:
    assert age_on(born, on) == expected


def test_age_on_refuses_birth_after_reference() -> None:
    with pytest.raises(InputError, match="born_after_reference"):
        age_on(_cal_date(2027, 1, 1), SEASON_START)


@pytest.mark.parametrize("born,playing_up,expected", [
    (_cal_date(2012, 9, 1), 0, AgeVerdict(14, "in_band", True, 0, 0)),
    (_cal_date(2010, 9, 2), 0, AgeVerdict(15, "in_band", True, 0, 0)),
    (_cal_date(2009, 9, 1), 3, AgeVerdict(17, "too_old", False, 0, 1)),
    (_cal_date(2013, 9, 1), 1, AgeVerdict(13, "playing_up", True, 1, 0)),
    (_cal_date(2013, 9, 1), 0, AgeVerdict(13, "too_young", False, 1, 0)),
    (_cal_date(2014, 9, 1), 1, AgeVerdict(12, "too_young", False, 2, 0)),
    (_cal_date(2014, 9, 1), 2, AgeVerdict(12, "playing_up", True, 2, 0))])
def test_check_age_band_categories(born: _cal_date, playing_up: int,
                                   expected: AgeVerdict) -> None:
    assert check_age_band(born, AgeBand(14, 16), SEASON_START, playing_up) == expected


def test_check_age_band_refuses_inverted_band() -> None:
    with pytest.raises(InputError, match="invalid_age_band"):
        check_age_band(_cal_date(2012, 1, 1), AgeBand(16, 14), SEASON_START)


@pytest.mark.parametrize("playing_up", [4, -1])
def test_check_age_band_refuses_playing_up_out_of_range(playing_up: int) -> None:
    with pytest.raises(InputError, match="invalid_playing_up"):
        check_age_band(_cal_date(2013, 1, 1), AgeBand(14, 16), SEASON_START, playing_up)


def test_audit_roster_accepts_balanced_squad() -> None:
    players = tuple(
        RosterPlayer(f"p{i}", "goalkeeper" if i < 2 else "midfielder", i + 1,
                     "u16" if i < 6 else "u18")
        for i in range(12))
    rules = RosterRules(11, 18, 2, 1, 99, (("u16", 5, 12), ("u18", 5, 12)))
    audit = audit_roster(players, rules)
    assert audit.ok is True
    assert (audit.size, audit.goalkeepers, audit.issues) == (12, 2, ())
    assert audit.group_counts == (("u16", 6), ("u18", 6))


def test_audit_roster_reports_every_breach_in_order() -> None:
    players = (
        RosterPlayer("p1", "midfielder", 8, "u16"),
        RosterPlayer("p1", "winger", 8, "u16"),
        RosterPlayer("", "", 0, ""),
        RosterPlayer("p9", "striker", 100, "u21"),
    )
    rules = RosterRules(5, 18, 1, 1, 99, (("u16", 3, 3), ("u18", 1, 4)))
    breaches = audit_roster(players, rules)
    assert breaches.ok is False
    assert breaches.issues == (
        "roster_too_small:4<5", "goalkeepers_short:0<1", "blank_player_id:2",
        "blank_position:", "blank_age_group:", "duplicate_player:p1x2",
        "duplicate_shirt:8x2", "shirt_out_of_range:=0", "shirt_out_of_range:p9=100",
        "quota_under:u16=2<3", "quota_under:u18=0<1", "unknown_age_group:u21")
    assert breaches.group_counts == (("u16", 2), ("u21", 1))


def test_audit_roster_flags_oversized_squad_only() -> None:
    trio = tuple(RosterPlayer(f"q{i}", "defender", i + 2, "u18") for i in range(3))
    audit = audit_roster(trio, RosterRules(1, 2, 0, 1, 99))
    assert audit.issues == ("roster_too_large:3>2",)


def test_audit_roster_flags_quota_over() -> None:
    pair = (RosterPlayer("a", "goalkeeper", 1, "u16"),
            RosterPlayer("b", "striker", 9, "u16"))
    audit = audit_roster(pair, RosterRules(1, 18, 1, 1, 99, (("u16", 0, 1),)))
    assert audit.issues == ("quota_over:u16=2>1",)


@pytest.mark.parametrize("rules,code", [
    (RosterRules(0, 18, 1, 1, 99), "invalid_roster_size"),
    (RosterRules(11, 10, 1, 1, 99), "invalid_roster_size"),
    (RosterRules(1, 18, 19, 1, 99), "invalid_goalkeeper_minimum"),
    (RosterRules(1, 18, 1, 0, 99), "invalid_shirt_range"),
    (RosterRules(1, 18, 1, 50, 49), "invalid_shirt_range"),
    (RosterRules(1, 18, 1, 1, 99, (("u16", 0, 5), ("u16", 0, 5))), "invalid_age_quota"),
    (RosterRules(1, 18, 1, 1, 99, (("u16", 6, 5),)), "invalid_age_quota"),
    (RosterRules(1, 18, 1, 1, 99, ((" ", 0, 5),)), "invalid_age_quota")])
def test_audit_roster_refuses_malformed_rules(rules: RosterRules, code: str) -> None:
    with pytest.raises(InputError, match=code):
        audit_roster((), rules)


def test_clearance_coverage_clips_to_season() -> None:
    clipped = clearance_coverage(
        (Clearance(_cal_date(2026, 8, 15), _cal_date(2026, 10, 15)),),
        season_start=SEASON_START, season_end=SEASON_END, as_of=SEASON_START)
    assert (clipped.covered_days, clipped.season_days) == (30, 30)
    assert clipped.gaps == ()
    assert clipped.next_expiry == _cal_date(2026, 10, 15)
    assert clipped.expiry_bucket == "within_90_days"
    assert clipped.fully_covered is True


def test_clearance_coverage_adjacent_clearances_are_continuous() -> None:
    adjacent = clearance_coverage(
        (Clearance(_cal_date(2026, 9, 11), SEASON_END),
         Clearance(SEASON_START, _cal_date(2026, 9, 10))),
        season_end=SEASON_END, season_start=SEASON_START, as_of=SEASON_START)
    assert adjacent.covered_days == 30
    assert adjacent.next_expiry == _cal_date(2026, 9, 10)
    assert (adjacent.expiry_bucket, adjacent.gaps) == ("within_30_days", ())


def test_clearance_coverage_reports_exact_gaps() -> None:
    gapped = clearance_coverage(
        (Clearance(_cal_date(2026, 9, 5), _cal_date(2026, 9, 10)),
         Clearance(_cal_date(2026, 9, 20), _cal_date(2026, 9, 25))),
        as_of=SEASON_START, season_start=SEASON_START, season_end=SEASON_END)
    assert gapped.covered_days == 12
    assert gapped.gaps == ((_cal_date(2026, 9, 1), _cal_date(2026, 9, 4), 4),
                           (_cal_date(2026, 9, 11), _cal_date(2026, 9, 19), 9),
                           (_cal_date(2026, 9, 26), _cal_date(2026, 9, 30), 5))
    assert gapped.fully_covered is False


def test_clearance_coverage_overlaps_do_not_double_count() -> None:
    overlapped = clearance_coverage(
        (Clearance(SEASON_START, _cal_date(2026, 9, 20)),
         Clearance(_cal_date(2026, 9, 10), SEASON_END)),
        SEASON_START, SEASON_END, _cal_date(2026, 9, 21))
    assert overlapped.covered_days == 30
    assert overlapped.next_expiry == SEASON_END
    assert overlapped.expiry_bucket == "within_30_days"


def test_clearance_coverage_without_any_clearance() -> None:
    empty = clearance_coverage((), season_start=SEASON_START,
                               as_of=SEASON_START, season_end=SEASON_END)
    assert empty.covered_days == 0
    assert empty.gaps == ((SEASON_START, SEASON_END, 30),)
    assert empty.next_expiry is None
    assert empty.expiry_bucket == "no_clearance"


def test_clearance_coverage_expired_before_season() -> None:
    expired = clearance_coverage(
        (Clearance(_cal_date(2026, 1, 1), _cal_date(2026, 6, 30)),),
        as_of=SEASON_START, season_end=SEASON_END, season_start=SEASON_START)
    assert (expired.covered_days, expired.expiry_bucket) == (0, "expired")
    assert expired.next_expiry is None


@pytest.mark.parametrize("expiry,bucket", [
    (_cal_date(2026, 9, 8), "within_7_days"),
    (_cal_date(2026, 9, 9), "within_30_days"),
    (_cal_date(2026, 10, 1), "within_30_days"),
    (_cal_date(2026, 10, 2), "within_90_days"),
    (_cal_date(2026, 11, 30), "within_90_days"),
    (_cal_date(2026, 12, 1), "beyond_90_days")])
def test_clearance_expiry_bucket_boundaries(expiry: _cal_date, bucket: str) -> None:
    bucketed = clearance_coverage((Clearance(SEASON_START, expiry),),
                                season_end=SEASON_END, as_of=SEASON_START,
                                season_start=SEASON_START)
    assert bucketed.expiry_bucket == bucket
    assert bucketed.next_expiry == expiry


def test_clearance_coverage_refuses_reversed_season() -> None:
    with pytest.raises(InputError, match="invalid_season_window"):
        clearance_coverage((), SEASON_END, SEASON_START, SEASON_START)


def test_clearance_coverage_refuses_reversed_clearance() -> None:
    with pytest.raises(InputError, match="invalid_clearance_interval"):
        clearance_coverage((Clearance(SEASON_END, SEASON_START),),
                           SEASON_START, SEASON_END, SEASON_START)


ADJACENT_BANS = (BanInterval(_cal_date(2026, 9, 5), _cal_date(2026, 9, 12)),
                 BanInterval(_cal_date(2026, 9, 13), _cal_date(2026, 9, 20)))


@pytest.mark.parametrize("on,eligible,until,remaining,following", [
    (_cal_date(2026, 9, 4), True, None, 0, _cal_date(2026, 9, 5)),
    (_cal_date(2026, 9, 5), False, _cal_date(2026, 9, 20), 16, None),
    (_cal_date(2026, 9, 20), False, _cal_date(2026, 9, 20), 1, None),
    (_cal_date(2026, 9, 21), True, None, 0, None)])
def test_suspension_status_merges_adjacent_bans(
        on: _cal_date, eligible: bool, until: _cal_date | None, remaining: int,
        following: _cal_date | None) -> None:
    status = suspension_status(ADJACENT_BANS, on)
    assert status.eligible_on_date is eligible
    assert status.active_until == until
    assert status.remaining_days == remaining
    assert status.next_ban_start == following


def test_suspension_status_overlapping_bans_and_future_spell() -> None:
    bans = (BanInterval(_cal_date(2026, 10, 1), _cal_date(2026, 10, 3)),
            BanInterval(SEASON_START, _cal_date(2026, 9, 10)),
            BanInterval(_cal_date(2026, 9, 5), _cal_date(2026, 9, 8)))
    during = suspension_status(bans, _cal_date(2026, 9, 6))
    assert (during.active_until, during.remaining_days) == (_cal_date(2026, 9, 10), 5)
    assert during.next_ban_start == _cal_date(2026, 10, 1)
    between = suspension_status(bans, _cal_date(2026, 9, 21))
    assert between.eligible_on_date is True
    assert between.next_ban_start == _cal_date(2026, 10, 1)


def test_suspension_status_without_bans() -> None:
    status = suspension_status((), SEASON_START)
    assert (status.eligible_on_date, status.remaining_days) == (True, 0)
    assert status.active_until is None and status.next_ban_start is None


def test_suspension_status_refuses_reversed_ban() -> None:
    with pytest.raises(InputError, match="invalid_ban_interval"):
        suspension_status((BanInterval(SEASON_END, SEASON_START),), SEASON_START)
