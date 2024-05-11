"""Discipline follow-through: serving ledgers and appeal effects.

A suspension is served fixture by fixture, sometimes across
competitions, and an appeal outcome changes what remains of a ban,
fine and points deduction.  This module judges both from plain
values so the domain adapter only gathers stored rows: every fixture
in the ledger is named counted or ignored with its reason, and every
appeal effect is exact integer arithmetic with its rounding stated.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import NamedTuple

from seasonline.discipline_appeals import appeal_refund
from seasonline.errors import require_input, require_positive, require_status
from seasonline.repository import Repository, atomic, json_ids
from seasonline.sql_shapes import SUSPENSION_CASE_JOINS, json_in
from seasonline.store import Row
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

SERVED_FIXTURE_STATUSES = ("played", "forfeited")
UPCOMING_FIXTURE_STATUSES = ("scheduled", "confirmed")


class ServingFixture(NamedTuple):
    """One fixture of the suspended player's team, as stored."""

    fixture_id: int  # team fixture that may serve the ban
    division_id: int
    scheduled_on: str
    status: str


class ServingEntry(NamedTuple):
    """One ledger line: a fixture counted, or ignored with its reason."""

    fixture_id: int  # fixture this ledger line judges
    division_id: int
    scheduled_on: str
    counted: bool
    reason: str


class DivisionServing(NamedTuple):
    """Counted and ignored fixtures within one competition."""

    division_id: int
    counted: int
    ignored: int


@dataclass(frozen=True, slots=True)
class ServingLedger(BlockerVerdict):
    """Fixture-by-fixture serving judgement for one suspension."""

    matches_banned: int
    scope_division_id: int | None
    entries: tuple[ServingEntry, ...]
    by_division: tuple[DivisionServing, ...]
    served: int
    remaining: int
    over_served: int
    completed_on: str | None
    next_counting_fixture_id: int | None


def assess_serving_ledger(
        *, matches_banned: int, starts_on: str,
        scope_division_id: int | None, fixtures: Iterable[ServingFixture],
        as_of: str) -> ServingLedger:
    """Judge which fixtures serve a ban, competition by competition.

    A fixture counts when the player's team played or forfeited it on
    or after the suspension start and on or before ``as_of``, in the
    scoped division when the case named one.  Fixtures past the ban
    still count and surface as ``over_served`` -- the ledger reports
    what happened, it does not rewrite it.  The next counting fixture
    is the earliest scheduled or confirmed in-scope fixture after
    ``as_of``; postponed fixtures never decrement the counter.
    """
    require_positive(matches_banned, "matches_banned",
                     f"matches banned must be positive, got {matches_banned}")
    start_day = parse_date(starts_on, field="starts_on")
    ledger_day = parse_date(as_of, field="as_of")
    require_input(ledger_day >= start_day, "serving_as_of",
                  "as_of must not precede the suspension start")
    ordered = sorted(fixtures, key=lambda row: (row.scheduled_on, row.fixture_id))
    ledger_entries: list[ServingEntry] = []
    division_counts: dict[int, list[int]] = {}
    served_total = 0
    completion_day: str | None = None
    next_counting: int | None = None
    for fixture_row in ordered:
        fixture_day = parse_date(fixture_row.scheduled_on, field="scheduled_on")
        in_scope = (scope_division_id is None
                    or fixture_row.division_id == scope_division_id)
        counted = False
        if fixture_day < start_day:
            entry_reason = "before_start"
        elif not in_scope:
            entry_reason = "wrong_division"
        elif fixture_row.status not in SERVED_FIXTURE_STATUSES:
            entry_reason = "not_played"
            if (fixture_row.status in UPCOMING_FIXTURE_STATUSES
                    and fixture_day > ledger_day and next_counting is None):
                next_counting = fixture_row.fixture_id
        elif fixture_day > ledger_day:
            entry_reason = "after_as_of"
        else:
            counted = True
            served_total += 1
            entry_reason = "counted" if served_total <= matches_banned else "beyond_ban"
            if served_total == matches_banned:
                completion_day = fixture_day.isoformat()
        ledger_entries.append(ServingEntry(
            fixture_id=fixture_row.fixture_id,
            division_id=fixture_row.division_id,
            scheduled_on=fixture_day.isoformat(), counted=counted,
            reason=entry_reason))
        bucket = division_counts.setdefault(fixture_row.division_id, [0, 0])
        bucket[0 if counted else 1] += 1
    return ServingLedger(
        matches_banned=matches_banned, scope_division_id=scope_division_id,
        entries=tuple(ledger_entries),
        by_division=tuple(DivisionServing(division_id, counts[0], counts[1])
                          for division_id, counts in sorted(division_counts.items())),
        served=served_total,
        remaining=max(0, matches_banned - served_total),
        over_served=max(0, served_total - matches_banned),
        completed_on=completion_day,
        next_counting_fixture_id=next_counting)


def suspension_serving(
        repo: Repository, suspension_id: int, *,
        as_of: str) -> dict[str, object]:
    """Serving ledger for one suspension at ``as_of``.

    Scope follows the case: a suspension from a case tied to a
    fixture serves only in that fixture's division, one with no case
    fixture serves in every competition the player's approved teams
    play in.  Team ids bind through ``json_each`` in one query, so a
    player registered with several teams costs no per-team reads.
    The stored ``matches_served`` counter is reported beside the
    recomputed served count with ``serving_drift`` flagging any
    disagreement instead of silently trusting either figure.
    """
    suspension_row = repo.store.query_one(
        "SELECT s.id, s.player_id, s.case_id, s.starts_on, s.ends_on,"
        " s.matches_banned, s.matches_served, s.status,"
        " cf.division_id AS scope_division_id"
        " FROM suspensions s" + SUSPENSION_CASE_JOINS + " WHERE s.id = ?",
        (suspension_id,))
    if suspension_row is None:
        repo.get("suspension", suspension_id)  # raises not_found
        suspension_row = {}
    player_id = int(suspension_row["player_id"])
    team_rows = repo.store.query(
        "SELECT DISTINCT team_id FROM registrations"
        " WHERE player_id = ? AND status = 'approved' ORDER BY team_id",
        (player_id,))
    team_ids = [int(row["team_id"]) for row in team_rows]
    serving_fixtures: list[Row] = []
    if team_ids:
        serving_fixtures = repo.store.query(
            "SELECT f.id AS fixture_id, f.division_id, f.scheduled_on, f.status"
            " FROM fixtures f WHERE (" + json_in("f.home_team_id")
            + " OR " + json_in("f.away_team_id") + ")"
            " ORDER BY f.scheduled_on, f.id",
            (json_ids(team_ids), json_ids(team_ids)))
    scope_value = suspension_row["scope_division_id"]
    ledger = assess_serving_ledger(
        matches_banned=int(suspension_row["matches_banned"]),
        starts_on=str(suspension_row["starts_on"]),
        scope_division_id=int(scope_value) if scope_value is not None else None,
        fixtures=[ServingFixture(int(row["fixture_id"]),
                                 int(row["division_id"]),
                                 str(row["scheduled_on"]), str(row["status"]))
                  for row in serving_fixtures],
        as_of=as_of)
    stored_served = int(suspension_row["matches_served"] or 0)
    return {
        "suspension_id": suspension_id, "player_id": player_id,
        "status": suspension_row["status"], "as_of": as_of,
        "starts_on": suspension_row["starts_on"],
        "scope_division_id": ledger.scope_division_id,
        "matches_banned": ledger.matches_banned, "served": ledger.served,
        "remaining": ledger.remaining, "over_served": ledger.over_served,
        "completed_on": ledger.completed_on,
        "next_counting_fixture_id": ledger.next_counting_fixture_id,
        "stored_matches_served": stored_served,
        "serving_drift": stored_served != ledger.served,
        "by_division": [row._asdict() for row in ledger.by_division],
        "entries": [entry._asdict() for entry in ledger.entries],
    }


APPEAL_OUTCOMES = ("upheld", "partially_upheld", "dismissed",
                   "withdrawn_before_hearing", "withdrawn_after_hearing")


@dataclass(frozen=True, slots=True)
class AppealEffects(BlockerVerdict):
    """What one appeal outcome does to fee, ban, fine and points."""

    outcome: str
    refund_cents: int
    retained_cents: int
    remaining_before: int
    remaining_after: int
    fine_payable_cents: int
    fine_waived_cents: int
    points_after: int
    sanction_lifted: bool


def assess_appeal_effects(
        *, outcome: str, fee_cents: int, matches_banned: int,
        matches_served: int, fine_cents: int,
        points_deducted: int) -> AppealEffects:
    """Judge the sanction left standing after an appeal outcome.

    The fee refund follows ``discipline_appeals.appeal_refund`` so the
    money rule has one home.  An upheld appeal lifts the whole
    sanction; a partially upheld appeal halves what remains -- ban
    matches, fine and points each floor-halved in the appellant's
    favour, never rounded up against them; dismissal and withdrawal
    leave the sanction exactly as decided, only the fee differs.
    Matches already served are never un-served: halving applies to
    the remaining ban, not the original.
    """
    require_input(outcome in APPEAL_OUTCOMES, "unknown_appeal_outcome",
                  f"outcome {outcome!r}")
    for label, value in (("matches_banned", matches_banned),
                         ("matches_served", matches_served),
                         ("fine_cents", fine_cents),
                         ("points_deducted", points_deducted)):
        require_input(value >= 0, f"appeal_{label}",
                      f"{label} must not be negative, got {value}")
    refund = appeal_refund(fee_cents, outcome)
    remaining_before = max(0, matches_banned - matches_served)
    if outcome == "upheld":
        remaining_after, fine_payable, points_after = 0, 0, 0
    elif outcome == "partially_upheld":
        remaining_after = remaining_before // 2
        fine_payable = fine_cents // 2
        points_after = points_deducted // 2
    else:
        remaining_after = remaining_before
        fine_payable = fine_cents
        points_after = points_deducted
    return AppealEffects(
        outcome=outcome, refund_cents=refund.refund_cents,
        retained_cents=refund.retained_cents,
        remaining_before=remaining_before, remaining_after=remaining_after,
        fine_payable_cents=fine_payable,
        fine_waived_cents=fine_cents - fine_payable,
        points_after=points_after,
        sanction_lifted=outcome == "upheld")


def _case_sanction_totals(repo: Repository, case_id: int) -> tuple[int, int, int]:
    """(matches banned, matches served, open fine cents) for one case."""
    ban_row = repo.store.query_one(
        "SELECT COALESCE(SUM(matches_banned), 0) AS banned,"
        " COALESCE(SUM(matches_served), 0) AS served"
        " FROM suspensions WHERE case_id = ?", (case_id,)) or {}
    fine_row = repo.store.query_one(
        "SELECT COALESCE(SUM(amount_cents), 0) AS open_cents FROM fines"
        " WHERE case_id = ? AND status IN ('imposed','invoiced')",
        (case_id,)) or {}
    return (int(ban_row.get("banned") or 0), int(ban_row.get("served") or 0),
            int(fine_row.get("open_cents") or 0))


def appeal_effects(
        repo: Repository, appeal_id: int, *,
        outcome: str) -> dict[str, object]:
    """Hypothetical effects of ``outcome`` on one appeal, writing nothing.

    The panel and the appellant can both see the exact refund, ban,
    fine and points each outcome leaves standing before anyone
    commits to it; withdrawal outcomes price the fee by hearing
    timing while the sanction itself stands either way.
    """
    effects_appeal = repo.get("appeal", appeal_id)
    case_row = repo.get("discipline-case", int(effects_appeal["case_id"]))
    banned_total, served_total, open_fine = _case_sanction_totals(
        repo, int(effects_appeal["case_id"]))
    effects = assess_appeal_effects(
        outcome=outcome, fee_cents=int(effects_appeal["fee_cents"] or 0),
        matches_banned=banned_total, matches_served=served_total,
        fine_cents=open_fine,
        points_deducted=int(case_row["points_deducted"] or 0))
    return {"appeal_id": appeal_id, "case_id": int(effects_appeal["case_id"]),
            "appeal_status": effects_appeal["status"], **asdict(effects)}


@atomic("withdraw_appeal", reason=True)
def withdraw_appeal(
        repo: Repository, appeal_id: int, *, withdrawn_on: str,
        reason: str, actor: str, at: str) -> dict[str, object]:
    """Withdraw an open appeal, refunding the fee by hearing timing.

    Withdrawing before the hearing date refunds three quarters of
    the fee, on or after it a quarter; either way the decided
    sanction stands untouched and the case returns to ``decided``.
    The refund is reported, not silently netted against anything:
    paying it out stays a money decision for the treasurer.
    """
    withdrawn_day = parse_date(withdrawn_on, field="withdrawn_on")
    withdrawn_appeal_row = repo.get("appeal", appeal_id)
    require_status(withdrawn_appeal_row, ("lodged", "hearing"),
                   "appeal_not_open", "appeal")
    hearing_value = withdrawn_appeal_row["hearing_on"]
    heard = (hearing_value is not None
             and withdrawn_day >= parse_date(str(hearing_value),
                                            field="hearing_on"))
    outcome = "withdrawn_after_hearing" if heard else "withdrawn_before_hearing"
    effects = appeal_effects(repo, appeal_id, outcome=outcome)
    repo.update("appeal", appeal_id, {"outcome_notes": reason.strip()}, actor=actor, at=at)
    withdrawn = repo.domain_transition(
        "appeal", appeal_id, "withdrawn", actor, at, reason=reason)
    repo.domain_transition(
        "discipline-case", int(withdrawn_appeal_row["case_id"]), "decided", actor, at)
    return {"appeal": withdrawn, "outcome": outcome,
            "refund_cents": effects["refund_cents"],
            "retained_cents": effects["retained_cents"],
            "remaining_after": effects["remaining_after"],
            "fine_payable_cents": effects["fine_payable_cents"],
            "points_after": effects["points_after"]}
