"""Seeded builders shared by domain tests: one home for test setup shapes."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any

from seasonline import (
    domain_bookings,
    domain_calendar,
    domain_compliance,
    domain_discipline,
    domain_eligibility,
    domain_fees,
    domain_integrity,
    domain_matchday,
    domain_officials,
    domain_operations,
    domain_payments,
    domain_playoffs,
    domain_results,
    domain_scheduling,
    domain_season,
    domain_sheets,
    domain_standings,
    domain_workflows,
    fees_closeout,
    fees_joining,
    fees_late,
    fees_plans,
    fees_refunds,
    playoff_awards,
    playoff_ceremony,
    playoff_summary,
    playoff_ties,
    refund_party,
    settlement_plan,
    writeoff_workflow,
)
from seasonline.errors import InputError, RefusalError, SeasonlineError
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

ACTOR = "secretary"
SEASON_AS_OF_ARGS = ("--season-id", "1", "--as-of", "2026-09-01")
AT = "2026-08-01T09:00:00Z"

def catalogue_commands() -> int:
    """Command count from the README canonical line, spelled once there.

    Census tests compare the live registry against this number, so a
    new verb updates the README (and generated index) only -- the
    count itself has exactly one home and cannot drift per test.
    """
    import re
    from pathlib import Path as _Path

    readme = (_Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    match = re.search(r"(\d+) entities, (\d+) reports, (\d+) integrity checks, "
                      r"(\d+) commands\.", readme)
    assert match is not None, "canonical catalogue line missing"
    return int(match.group(4))


def board_lines(board: dict[str, Any]) -> list[dict[str, Any]]:
    """A board's ``lines`` rows, asserted a list once for every suite."""
    lines = board["lines"]
    assert isinstance(lines, list), "board lines must be a list"
    return lines

@contextmanager
def refused(code: str, exc: type[SeasonlineError] = RefusalError,
            message: str = "") -> Iterator[None]:
    """Assert a call refuses with exactly this stable error code."""
    try:
        yield
    except exc as caught:
        assert caught.code == code, f"expected refusal {code}, got {caught.code}"
        assert message in caught.message, f"{message!r} not in {caught.message!r}"
    else:
        raise AssertionError(f"expected refusal {code}, call succeeded")


def assert_refusals(cases: Iterable[tuple[object, object]],
                    exc: type[SeasonlineError] = InputError) -> None:
    """Run a (code, call) refusal table; either tuple order is accepted
    so tables written call-first need no transcription to share this."""
    for first, second in cases:
        code, call = ((first, second) if isinstance(first, str)
                      else (second, first))
        if not isinstance(code, str) or not callable(call):
            raise AssertionError(f"malformed refusal case {(first, second)!r}")
        with refused(code, exc):
            call()


class RefusalBatch:
    """Refusal cases declared as statements under one labelled batch.

    ``with refusal_batch("loan_rules") as case: case(code, call)``
    replaces a tuple table plus a separate assert line: the label names
    the batch in failure output, and each case keeps its exact code and
    call.  Cases run on clean exit; an error inside the block propagates
    untouched instead of being masked by case execution.
    """

    def __init__(self, label: str,
                 exc: type[SeasonlineError] = InputError) -> None:
        self._label = label
        self._exc = exc
        self._cases: list[tuple[str, Any]] = []

    def __enter__(self) -> RefusalBatch:
        return self

    def case(self, code: str, call: Any) -> RefusalBatch:
        self._cases.append((code, call))
        return self

    __call__ = case

    def __exit__(self, exc_type: object, exc: object,
                 traceback: object) -> bool:
        if exc_type is not None:
            return False
        if not self._cases:
            raise AssertionError(f"refusal batch {self._label} is empty")
        try:
            assert_refusals(self._cases, self._exc)
        except AssertionError as failure:
            raise AssertionError(
                f"refusal batch {self._label}: {failure}") from failure
        return False


def refusal_batch(label: str,
                  exc: type[SeasonlineError] = InputError) -> RefusalBatch:
    """Open a labelled refusal batch; see :class:`RefusalBatch`."""
    return RefusalBatch(label, exc)


def _actor_call(func: Any, repo: Repository, *args: Any, **kwargs: Any) -> Any:
    """Call a domain verb with the shared test actor and clock."""
    return func(repo, *args, actor=ACTOR, at=AT, **kwargs)


def _row_call(func: Any, repo: Repository, row: dict[str, Any], **kwargs: Any) -> Any:
    """Actor call naming a stored row by id, spelled once."""
    return _actor_call(func, repo, int(row["id"]), **kwargs)


def _defaults_call(func: Any, repo: Repository, defaults: dict[str, Any],
                   overrides: dict[str, Any], *args: Any) -> Any:
    """Call with factory defaults under caller overrides, one merge home.

    The shared actor/clock fill in only when the domain verb declares
    them, so read-only previews share the same wrapper shape as writes.
    """
    import inspect

    merged = {**defaults, **overrides}
    params = inspect.signature(func).parameters
    if "actor" in params:
        merged.setdefault("actor", ACTOR)
    if "at" in params:
        merged.setdefault("at", AT)
    return func(repo, *args, **merged)


_counter = 0


def _unique(prefix: str) -> str:
    global _counter
    _counter += 1
    return f"{prefix}{_counter}"


def _create(repo: Repository, entity: str, payload: dict[str, Any],
            overrides: dict[str, Any], default_status: str | None) -> dict[str, Any]:
    """One factory write path: merge overrides, lift status, create audited."""
    merged = {**payload, **overrides}
    if default_status is None:
        return repo.create(entity, merged, actor=ACTOR, at=AT)
    return repo.create(entity, merged, actor=ACTOR, at=AT,
                       status=merged.pop("status", default_status))


def make_league(repo: Repository, **overrides: Any) -> dict[str, Any]:
    return _create(repo, "league", {"name": "Test League", "code": _unique("TL"),
                                    "sport": "football"}, overrides, None)


def make_season(repo: Repository, league_id: int, **overrides: Any) -> dict[str, Any]:
    return _create(repo, "season", {"league_id": league_id, "name": "2026-27", "starts_on":
        "2026-09-05", "ends_on": "2027-05-29", "registration_opens_on": "2026-07-01",
        "registration_closes_on": "2026-09-30"}, overrides, "active")


def make_division(repo: Repository, season_id: int, **overrides: Any) -> dict[str, Any]:
    return _create(repo, "division", {"season_id": season_id, "name": "Premier", "tier": 1,
        "roster_min": 2, "roster_max": 4, "match_minutes": 90, "turnaround_minutes": 30,
        "rest_days": 2}, overrides, "active")


def make_team(repo: Repository, division_id: int, name: str, **overrides: Any) -> dict[str, Any]:
    return _create(repo, "team", {
        "division_id": division_id, "name": name, "short_name": name[:3].upper(),
        "contact_email": f"{name.split()[0].lower()}@example.org"}, overrides, "active")


def make_player(repo: Repository, name: str, **overrides: Any) -> dict[str, Any]:
    return _create(repo, "player", {"full_name": name, "date_of_birth": "2004-03-10", "email":
        f"{name.split()[0].lower()}@example.org"}, overrides, "active")


def make_venue(repo: Repository, name: str = "Arena", **overrides: Any) -> dict[str, Any]:
    return _create(repo, "venue", {"name": _unique(name + " "),
                                   "city": "Example City", "pitches": 2}, overrides, None)


def set_division_fields(repo: Repository, setup: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """Update the setup division in one call (age band, zones, limits)."""
    return repo.update("division", int(setup["division"]["id"]), fields, actor=ACTOR, at=AT)


def make_suspension(repo: Repository, player: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Active suspension for a player from 2026-09-01, two matches."""
    return _create(repo, "suspension", {"player_id": player["id"], "starts_on": "2026-09-01",
        "matches_banned": 2, "reason": "violent conduct"}, overrides, "active")


def make_case(repo: Repository, player: dict[str, Any], team: dict[str, Any],
              offence: str = "dissent", reported_on: str = "2026-09-06",
              **kwargs: Any) -> dict[str, Any]:
    """Reported discipline case for a player/team with shared actor."""
    return domain_discipline.report_case(repo, offence=offence, reported_on=reported_on,
        actor=ACTOR, at=AT, player_id=int(player["id"]), team_id=int(team["id"]), **kwargs)


def charge_case(repo: Repository, case: dict[str, Any],
                hearing_on: str = "2026-09-10") -> dict[str, Any]:
    """Charge a case for a hearing with the shared actor/clock."""
    return _row_call(domain_discipline.charge_case, repo, case, hearing_on=hearing_on)


def decide_case(repo: Repository, case: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Decide a case on 2026-09-10 unless overridden, shared actor."""
    return domain_discipline.decide_case(repo, int(case["id"]),
        **{"actor": ACTOR, "at": AT, "decided_on": "2026-09-10", **overrides})


def lodge_appeal(repo: Repository, case: dict[str, Any], *, lodged_on: str = "2026-09-12",
                 grounds: str = "video shows no contact", **kwargs: Any) -> dict[str, Any]:
    """Lodge an appeal against a decided case, shared actor/clock."""
    return _row_call(domain_discipline.lodge_appeal, repo, case,
                     lodged_on=lodged_on, grounds=grounds, **kwargs)


def decide_appeal(repo: Repository, appeal: dict[str, Any], *,
                  uphold: bool = True) -> dict[str, Any]:
    """Decide a lodged appeal with the shared actor/clock."""
    return _row_call(domain_discipline.decide_appeal, repo, appeal, uphold=uphold)


def division_id(setup: dict[str, Any]) -> int:
    """The setup division's id, spelled once for view tests."""
    return int(setup["division"]["id"])


def setup_ids(setup: dict[str, Any]) -> dict[str, int]:
    """Named ids of a league_setup, so tests stop re-spelling int(row["id"])."""
    return {key: int(setup[key]["id"]) for key in ("league", "season", "division", "venue")}


def team_ids(setup: dict[str, Any]) -> list[int]:
    return [int(team["id"]) for team in setup["teams"]]


def register_pending(repo: Repository, player: dict[str, Any],
                     team: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Register a player for a team, left pending for the test to decide."""
    return domain_eligibility.register_player(
        repo, player_id=int(player["id"]), team_id=int(team["id"]),
        **{"registered_on": "2026-08-15", "actor": ACTOR, "at": AT, **kwargs})


def register_approved(
    repo: Repository, player_id: int, team_id: int, **kwargs: Any) -> dict[str, Any]:
    registration = domain_eligibility.register_player(repo, player_id=player_id, team_id=team_id,
        registered_on=kwargs.pop("registered_on", "2026-08-15"),
        actor=ACTOR, at=AT, consent_recorded=True, **kwargs,)
    return domain_eligibility.decide_registration(
        repo, int(registration["id"]), approve=True, actor=ACTOR, at=AT)


def register_for(repo: Repository, player: dict[str, Any],
                 team: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Approved registration from player/team rows, ids spelled once."""
    return register_approved(repo, int(player["id"]), int(team["id"]), **kwargs)


def make_registered_player(repo: Repository, name: str, team: dict[str, Any],
                           **overrides: Any) -> dict[str, Any]:
    """A player created and approved for ``team`` in one call."""
    player = make_player(repo, name, **overrides)
    register_for(repo, player, team)
    return player


def league_setup(
    repo: Repository, team_names: tuple[str, ...] = ("Alpha", "Beta")) -> dict[str, Any]:
    """League + season + division + named active teams + one venue."""
    league = make_league(repo)
    season = make_season(repo, int(league["id"]))
    division = make_division(repo, int(season["id"]))
    venue = make_venue(repo)
    teams = [make_team(repo, int(division["id"]), name) for name in team_names]
    return {"league": league, "season": season, "division": division,
        "venue": venue, "teams": teams,}


def make_fixture(repo: Repository, setup: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Alpha v Beta at the setup venue, 2026-09-05 15:00 unless overridden."""
    return _defaults_call(domain_scheduling.schedule_fixture, repo, {"division_id":
        int(setup["division"]["id"]), "home_team_id": int(setup["teams"][0]["id"]),
        "away_team_id": int(setup["teams"][1]["id"]), "round_number": 1, "scheduled_on":
        "2026-09-05", "kickoff_at": "15:00", "venue_id": int(setup["venue"]["id"]), "pitch": 1,
        }, overrides)


def round_robin(repo: Repository, setup: dict[str, Any], **overrides: Any) -> list[dict[str, Any]]:
    """Generate the setup division calendar at its venue, 2026-09-05 15:00."""
    return _defaults_call(domain_calendar.generate_round_robin, repo, {"division_id":
        int(setup["division"]["id"]), "first_round_on": "2026-09-05", "kickoff_at": "15:00",
        "venue_id": int(setup["venue"]["id"])}, overrides)


def calendar_preview(repo: Repository, setup: dict[str, Any]) -> dict[str, Any]:
    """Mirrored calendar preview for the setup division, 2026-09-05 15:00."""
    return domain_calendar.calendar_plan(repo, division_id=int(setup["division"]["id"]),
        first_round_on="2026-09-05", kickoff_at="15:00")


def assign_official(repo: Repository, fixture: dict[str, Any],
                    official: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Assign an official as referee with the shared actor/clock."""
    return _defaults_call(domain_officials.assign_official, repo, {"fixture_id":
        int(fixture["id"]), "official_id": int(official["id"]), "assignment_role": "referee",},
        overrides)


def record_result(repo: Repository, fixture: dict[str, Any], home_score: int,
                  away_score: int, *, recorded_on: str = "2026-09-05",
                  **overrides: Any) -> dict[str, Any]:
    """Record a result for a fixture row with the shared actor/clock."""
    return _row_call(domain_results.record_result, repo, fixture, home_score=home_score,
        away_score=away_score, recorded_on=recorded_on, **overrides)


def record_event(repo: Repository, fixture: dict[str, Any],
                 team: dict[str, Any], event_type: str, minute: int,
                 player: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record a match event with the shared actor/clock."""
    return _row_call(domain_results.record_event, repo, fixture, team_id=int(team["id"]),
        event_type=event_type, minute=minute, player_id=int(player["id"]) if player is not None
        else None)


def _row_id(row_or_id: dict[str, Any] | int) -> int:
    return int(row_or_id["id"]) if isinstance(row_or_id, dict) else row_or_id


def verify_result(repo: Repository, result: dict[str, Any] | int) -> dict[str, Any]:
    """Verify a recorded/disputed result with the shared actor/clock."""
    return domain_results.verify_result(repo, _row_id(result), actor=ACTOR, at=AT)


def dispute_result(repo: Repository, result: dict[str, Any] | int, reason: str) -> dict[str, Any]:
    """Dispute a result for ``reason`` with the shared actor/clock."""
    return domain_results.dispute_result(repo, _row_id(result), actor=ACTOR, at=AT, reason=reason)


def void_result(repo: Repository, result: dict[str, Any] | int, reason: str) -> dict[str, Any]:
    """Void a result for ``reason``; fixture returns to scheduled."""
    return domain_results.void_result(repo, _row_id(result), actor=ACTOR, at=AT, reason=reason)


def forfeit_fixture(repo: Repository, fixture: dict[str, Any],
                    team: dict[str, Any], *, recorded_on: str = "2026-09-05",
                    reason: str = "failed to field a team") -> dict[str, Any]:
    """Forfeit ``fixture`` by ``team`` at the season forfeit score."""
    return _row_call(domain_results.forfeit_fixture, repo, fixture,
                     forfeiting_team_id=int(team["id"]), recorded_on=recorded_on, reason=reason)


def abandon_fixture(repo: Repository, fixture: dict[str, Any], reason: str) -> dict[str, Any]:
    """Abandon a fixture for ``reason`` with the shared actor/clock."""
    return _row_call(domain_results.abandon_fixture, repo, fixture, reason=reason)


def fixture_conflicts(repo: Repository, setup: dict[str, Any], home: dict[str, Any] | int,
                      away: dict[str, Any] | int, **overrides: Any) -> list[str]:
    """Conflict list for a proposed fixture in the setup division.

    Defaults mirror ``make_fixture`` (setup venue, pitch 1, 2026-09-05
    15:00) so a test names only the dimension it is probing -- pitch,
    kickoff, rest hours -- instead of re-spelling the whole proposal.
    """
    return _defaults_call(domain_scheduling.fixture_conflicts, repo, {"division_id":
        int(setup["division"]["id"]), "home_team_id": _row_id(home), "away_team_id":
        _row_id(away), "venue_id": int(setup["venue"]["id"]), "pitch": 1, "scheduled_on":
        "2026-09-05", "kickoff_at": "15:00"}, overrides)


def submit_sheet(repo: Repository, fixture: dict[str, Any],
                 team: dict[str, Any], starters: list[dict[str, Any]],
                 bench: list[dict[str, Any]] | None = None, **overrides: Any) -> dict[str, Any]:
    """Submit a team sheet naming player rows, shared actor/clock."""
    args: dict[str, Any] = {
        "team_id": int(team["id"]), "starters": ",".join(str(int(p["id"])) for p in starters),
        "substitutes": ",".join(str(int(p["id"])) for p in (bench or [])),
        "submitted_on": "2026-09-04", "actor": ACTOR, "at": AT}
    return domain_sheets.submit_team_sheet(repo, int(fixture["id"]), **{**args, **overrides})


def lineup_check(repo: Repository, fixture: dict[str, Any], team: dict[str, Any]) -> dict[str, Any]:
    """Kickoff lineup verdict for a team's sheet on a fixture."""
    return domain_sheets.lineup_check(repo, int(fixture["id"]), team_id=int(team["id"]))


def lock_sheet(repo: Repository, sheet: dict[str, Any]) -> dict[str, Any]:
    """Lock a submitted sheet with the shared actor/clock."""
    return _row_call(domain_sheets.lock_team_sheet, repo, sheet)


def issue_kit(repo: Repository, item: dict[str, Any], quantity: int) -> dict[str, Any]:
    """Issue kit stock with the shared actor/clock."""
    return _row_call(domain_workflows.issue_kit, repo, item, quantity=quantity)


def return_kit(repo: Repository, item: dict[str, Any], quantity: int,
               damaged: int = 0) -> dict[str, Any]:
    """Return kit stock, noting damaged units, shared actor/clock."""
    return _row_call(domain_workflows.return_kit, repo, item, quantity=quantity, damaged=damaged)


def request_booking(repo: Repository, setup: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Request the setup venue pitch 1, 2026-09-06 10:00-12:00."""
    return _defaults_call(domain_bookings.request_booking, repo, {"venue_id":
        int(setup["venue"]["id"]), "booked_on": "2026-09-06", "starts_at": "10:00", "ends_at":
        "12:00", "pitch": 1, "purpose": "training"}, overrides)


def confirm_booking(repo: Repository, booking: dict[str, Any]) -> dict[str, Any]:
    """Confirm a requested booking with the shared actor/clock."""
    return _row_call(domain_bookings.confirm_booking, repo, booking)


def cancel_booking(repo: Repository, booking: dict[str, Any], reason: str) -> dict[str, Any]:
    """Cancel a booking for ``reason`` with the shared actor/clock."""
    return _row_call(domain_bookings.cancel_booking, repo, booking, reason=reason)


def record_substitution(repo: Repository, fixture: dict[str, Any],
                        team: dict[str, Any], off: dict[str, Any], on: dict[str, Any], minute: int,
                        **kwargs: Any) -> dict[str, Any]:
    """Record a substitution between player rows, shared actor/clock."""
    return _row_call(domain_sheets.record_substitution, repo, fixture, team_id=int(team["id"]),
        off_player_id=int(off["id"]), on_player_id=int(on["id"]), minute=minute, **kwargs)


def withdraw_sheet(repo: Repository, sheet: dict[str, Any], reason: str) -> dict[str, Any]:
    """Withdraw a sheet for ``reason`` with the shared actor/clock."""
    return _row_call(domain_sheets.withdraw_team_sheet, repo, sheet, reason=reason)


def void_invoice(repo: Repository, invoice: dict[str, Any], reason: str) -> dict[str, Any]:
    """Void an invoice for ``reason`` with the shared actor/clock."""
    return _row_call(domain_payments.void_invoice, repo, invoice, reason=reason)


def decide_registration(repo: Repository, registration: dict[str, Any], *, approve: bool = True,
                        reason: str = "") -> dict[str, Any]:
    """Decide a pending registration with the shared actor/clock."""
    return _row_call(domain_eligibility.decide_registration, repo, registration,
                     approve=approve, reason=reason)


def send_communication(repo: Repository, comm: dict[str, Any],
                       sent_on: str = "2026-08-25") -> dict[str, Any]:
    """Send a draft communication on ``sent_on``, shared actor/clock."""
    return _row_call(domain_operations.send_communication, repo, comm, sent_on=sent_on)


def request_transfer(repo: Repository, player: dict[str, Any], to_team: dict[str, Any],
                     **overrides: Any) -> dict[str, Any]:
    """Request a transfer dated 2026-10-01 unless overridden."""
    return _defaults_call(domain_operations.request_transfer, repo, {"player_id":
        int(player["id"]), "to_team_id": int(to_team["id"]), "requested_on": "2026-09-15",},
        overrides)


def decide_transfer(repo: Repository, transfer: dict[str, Any], *,
                    approve: bool, **kwargs: Any) -> dict[str, Any]:
    """Decide a transfer with the shared actor/clock and clearance."""
    kwargs.setdefault("clearance_certificate", True)
    return _row_call(domain_operations.decide_transfer, repo, transfer, approve=approve, **kwargs)


def respond_waitlist(repo: Repository, entry: dict[str, Any], *,
                     accept: bool, on: str) -> dict[str, Any]:
    """Respond to a waitlist offer with the shared actor/clock."""
    return _row_call(domain_operations.respond_waitlist_offer, repo, entry, accept=accept, on=on)


def resolve_incident(repo: Repository, incident: dict[str, Any], resolution: str) -> dict[str, Any]:
    """Resolve an incident with the shared actor/clock."""
    return _row_call(domain_workflows.resolve_incident, repo, incident, resolution=resolution)


def report_incident(repo: Repository, fixture: dict[str, Any] | None = None,
                    **overrides: Any) -> dict[str, Any]:
    """Report a serious floodlight incident on the fixture date."""
    args: dict[str, Any] = {"severity": "serious", "description": "Floodlight failure",
        "reported_by": "Match delegate", "occurred_on": "2026-09-05",
        "reported_at": "2026-09-05T16:40:00", "actor": ACTOR, "at": AT}
    fixture_id = int(fixture["id"]) if fixture is not None else None
    return domain_matchday.report_incident(repo, fixture_id, **{**args, **overrides})


def advance_season(repo: Repository, season: int | dict[str, Any],
                   as_of: str, **overrides: Any) -> dict[str, Any]:
    """Advance a season id or setup dict at ``as_of``, shared actor/clock."""
    season_id = season if isinstance(season, int) else int(season["season"]["id"])
    args: dict[str, Any] = {"as_of": as_of, "actor": ACTOR, "at": AT}
    return domain_season.advance_season(repo, season_id, **{**args, **overrides})


def archive_season(repo: Repository, season_id: int, as_of: str, **kwargs: Any) -> dict[str, Any]:
    """Archive a season at ``as_of`` with the shared actor/clock."""
    return domain_season.archive_season(repo, season_id, as_of=as_of, actor=ACTOR, at=AT, **kwargs)


def record_clearance(repo: Repository, player: int | dict[str, Any],
                     **overrides: Any) -> dict[str, Any]:
    """Record a one-year clearance from 2026-08-01 unless overridden."""
    player_id = player if isinstance(player, int) else int(player["id"])
    return _defaults_call(domain_compliance.record_clearance, repo, {"player_id": player_id,
                            "cleared_on": "2026-08-01", "expires_on": "2027-08-01",}
                       , overrides)


def revoke_clearance(repo: Repository, clearance: dict[str, Any], reason: str) -> dict[str, Any]:
    """Revoke a clearance for ``reason`` with the shared actor/clock."""
    return _row_call(domain_compliance.revoke_clearance, repo, clearance, reason=reason)


def refresh_documents(repo: Repository, as_of: str) -> dict[str, int]:
    """Refresh document statuses at ``as_of``, shared actor/clock."""
    return domain_compliance.refresh_documents(repo, as_of=as_of, actor=ACTOR, at=AT)


def clearance_on(repo: Repository, player: dict[str, Any], on: str) -> dict[str, Any] | None:
    """Clearance covering a player row on an ISO date, if any."""
    return domain_compliance.clearance_on(repo, int(player["id"]), on=on)


def create_invoice(repo: Repository, setup: dict[str, Any], *,
                   description: str, issued_on: str = "2026-08-01",
                   **kwargs: Any) -> dict[str, Any]:
    """Draft invoice for the setup season, shared actor/clock."""
    return domain_fees.create_invoice(repo, season_id=int(setup["season"]["id"]),
        issued_on=issued_on, description=description, actor=ACTOR, at=AT, **kwargs)


def issue_invoice(repo: Repository, invoice: dict[str, Any],
                  as_of: str = "2026-08-01") -> dict[str, Any]:
    """Issue a draft invoice at ``as_of``, shared actor/clock."""
    return _row_call(domain_fees.issue_invoice, repo, invoice, as_of=as_of)


def add_invoice_line(repo: Repository, invoice: dict[str, Any], *, description: str, quantity: int,
                     unit_cents: int) -> dict[str, Any]:
    """Add a priced line to an invoice, shared actor/clock."""
    return _row_call(domain_fees.add_invoice_line, repo, invoice,
                     description=description, quantity=quantity, unit_cents=unit_cents)


def result_confirmation(repo: Repository, result: dict[str, Any], as_of: str) -> dict[str, Any]:
    """Confirmation state view for a result row at ``as_of``."""
    return domain_results.result_confirmation(repo, int(result["id"]), as_of=as_of)


def team_squad(repo: Repository, setup: dict[str, Any],
               team: dict[str, Any]) -> list[dict[str, Any]]:
    """Approved squad for a team in the setup season."""
    return domain_eligibility.squad(repo, int(team["id"]), season_id=int(setup["season"]["id"]))


def roster_status(repo: Repository, setup: dict[str, Any], team: dict[str, Any]) -> dict[str, Any]:
    """Roster counts for a team in the setup season."""
    return domain_eligibility.roster_status(
        repo, int(team["id"]), season_id=int(setup["season"]["id"]))


def release_player(repo: Repository, registration: dict[str, Any], reason: str) -> dict[str, Any]:
    """Release an approved registration, shared actor/clock."""
    return _row_call(domain_eligibility.release_player, repo, registration, reason=reason)


def eligibility_findings(repo: Repository, player: dict[str, Any], team: dict[str, Any],
                         on: str) -> list[dict[str, Any]]:
    """Coded eligibility findings for player/team rows at an ISO date."""
    return domain_eligibility.eligibility_findings(repo, player_id=int(player["id"]),
        team_id=int(team["id"]), on=parse_date(on))


def correct_result(repo: Repository, result: dict[str, Any], home_score: int, away_score: int, *,
                   corrected_on: str = "2026-09-10",
                   reason: str = "referee report amended") -> dict[str, Any]:
    """Correct a result score with the shared actor/clock."""
    return _row_call(domain_results.correct_result, repo, result, home_score=home_score,
        away_score=away_score, corrected_on=corrected_on, reason=reason)


def dismiss_case(repo: Repository, case: dict[str, Any], reason: str) -> dict[str, Any]:
    """Dismiss a discipline case for ``reason``, shared actor/clock."""
    return _row_call(domain_discipline.dismiss_case, repo, case, reason=reason)


def card_totals(repo: Repository, setup: dict[str, Any]) -> list[dict[str, Any]]:
    """Card totals for the setup season."""
    return domain_discipline.card_totals(repo, season_id=int(setup["season"]["id"]))


def refresh_suspensions(repo: Repository, as_of: str) -> int:
    """Refresh served suspensions at ``as_of``, shared actor/clock."""
    return domain_discipline.refresh_suspensions(repo, as_of=as_of, actor=ACTOR, at=AT)


def player_banned_on(repo: Repository, player_id: int, on: str) -> dict[str, Any] | None:
    """Active suspension covering a player id on an ISO date, if any."""
    return domain_discipline.player_banned_on(repo, player_id, on=on)


def report_case(repo: Repository, *, offence: str, reported_on: str,
                **kwargs: Any) -> dict[str, Any]:
    """Report a discipline case with the shared actor/clock."""
    return domain_discipline.report_case(repo, offence=offence, reported_on=reported_on,
        actor=ACTOR, at=AT, **kwargs)


def schedule_fixture(repo: Repository, setup: dict[str, Any], *,
                     division_id: int, home: dict[str, Any],
                     away: dict[str, Any], scheduled_on: str,
                     round_number: int, pitch: int = 1) -> dict[str, Any]:
    """Schedule a 15:00 fixture at the setup venue, shared actor/clock."""
    return domain_scheduling.schedule_fixture(repo, division_id=division_id,
        home_team_id=int(home["id"]), away_team_id=int(away["id"]), round_number=round_number,
        scheduled_on=scheduled_on, kickoff_at="15:00", actor=ACTOR, at=AT,
        venue_id=int(setup["venue"]["id"]), pitch=pitch)


def officials_plan(repo: Repository, fixture: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Crew plan for a fixture row."""
    return domain_officials.officials_plan(repo, fixture_id=int(fixture["id"]), **kwargs)


def postpone_fixture(repo: Repository, fixture: dict[str, Any], reason: str) -> dict[str, Any]:
    """Postpone a fixture for ``reason``, shared actor/clock."""
    return _row_call(domain_scheduling.postpone_fixture, repo, fixture, reason=reason)


def cancel_fixture(repo: Repository, fixture: dict[str, Any], reason: str) -> dict[str, Any]:
    """Cancel a fixture for ``reason``, shared actor/clock."""
    return _row_call(domain_scheduling.cancel_fixture, repo, fixture, reason=reason)


def reschedule_fixture(repo: Repository, fixture: dict[str, Any], *,
                       scheduled_on: str, kickoff_at: str = "15:00",
                       **kwargs: Any) -> dict[str, Any]:
    """Reschedule a fixture with the shared actor/clock."""
    return _row_call(domain_scheduling.reschedule_fixture, repo, fixture,
                     scheduled_on=scheduled_on, kickoff_at=kickoff_at, **kwargs)


def reschedule_plan(repo: Repository, fixture: dict[str, Any], *,
                    scheduled_on: str, kickoff_at: str = "15:00", **kwargs: Any) -> dict[str, Any]:
    """Reschedule preview for a fixture row."""
    return domain_scheduling.reschedule_plan(repo, int(fixture["id"]), scheduled_on=scheduled_on,
        kickoff_at=kickoff_at, **kwargs)


def fixture_readiness(repo: Repository, fixture: dict[str, Any],
                      as_of: str = "2026-09-01") -> dict[str, Any]:
    """Readiness view for a fixture row at ``as_of``."""
    return domain_matchday.fixture_readiness(repo, int(fixture["id"]), as_of=as_of)


def confirm_fixture(repo: Repository, fixture: dict[str, Any],
                    as_of: str = "2026-09-01") -> dict[str, Any]:
    """Confirm a fixture at ``as_of`` with the shared actor/clock."""
    return _row_call(domain_matchday.confirm_fixture, repo, fixture, as_of=as_of)


def respond_assignment(repo: Repository, assignment: dict[str, Any], *,
                       accept: bool = True, on: str = "2026-08-20",
                       **kwargs: Any) -> dict[str, Any]:
    """Respond to an assignment offer, shared actor/clock."""
    return _row_call(domain_officials.respond_assignment, repo, assignment,
                     accept=accept, on=on, **kwargs)


def complete_assignment(repo: Repository, assignment: dict[str, Any],
                        **kwargs: Any) -> dict[str, Any]:
    """Complete an assignment, shared actor/clock."""
    return _row_call(domain_officials.complete_assignment, repo, assignment, **kwargs)


def assignment_conflicts(repo: Repository, fixture: dict[str, Any], official: dict[str, Any],
                         role: str = "referee") -> list[str]:
    """Assignment conflict messages for an official/role on a fixture."""
    return domain_officials.assignment_conflicts(repo, fixture_id=int(fixture["id"]),
        official_id=int(official["id"]), assignment_role=role)


def unassigned_fixtures(repo: Repository, setup: dict[str, Any],
                        as_of: str = "2026-09-01") -> list[dict[str, Any]]:
    """Fixtures without a referee in the setup division from ``as_of``."""
    return domain_officials.unassigned_fixtures(
        repo, division_id=int(setup["division"]["id"]), as_of=as_of)


def registered_squad(repo: Repository, team: dict[str, Any], names: tuple[str, ...], *,
                     cleared: bool = False) -> list[dict[str, Any]]:
    """Registered players for a team, optionally medically cleared."""
    players = [make_registered_player(repo, name, team) for name in names]
    if cleared:
        for player in players:
            record_clearance(repo, player, expires_on="2027-06-30", provider="Club Medic")
    return players


def official_eligibility(repo: Repository, fixture: dict[str, Any],
                         official: dict[str, Any], role: str, **kwargs: Any) -> dict[str, Any]:
    """Eligibility verdict for an official/role on a fixture."""
    return domain_officials.official_eligibility(repo, fixture_id=int(fixture["id"]),
        official_id=int(official["id"]), assignment_role=role, **kwargs)


def official_statement(repo: Repository, setup: dict[str, Any],
                       official: dict[str, Any]) -> dict[str, Any]:
    """Fee/travel statement for an official in the setup season."""
    return domain_officials.official_statement(
        repo, int(official["id"]), season_id=int(setup["season"]["id"]))


def season_outcomes(repo: Repository, setup: dict[str, Any], as_of: str) -> dict[str, Any]:
    """Season outcomes for the setup division at ``as_of``."""
    return domain_standings.season_outcomes(repo, int(setup["division"]["id"]), as_of=as_of)


def counted_results(repo: Repository, setup: dict[str, Any], as_of: str) -> list[dict[str, Any]]:
    """Counted results for the setup division at ``as_of``."""
    return domain_standings.counted_results(repo, int(setup["division"]["id"]), as_of=as_of)


def confirmed_referee(repo: Repository, fixture: dict[str, Any], name: str = "Ref One",
                      level: int = 6) -> dict[str, Any]:
    """Assign and confirm a referee for a fixture; return the official."""
    official = make_official(repo, name, qualification_level=level)
    respond_assignment(repo, assign_official(repo, fixture, official))
    return official


def approved_squads(repo: Repository, setup: dict[str, Any], per_team: int = 2) -> None:
    """Register ``per_team`` approved players for every setup team."""
    for team in setup["teams"]:
        for index in range(per_team):
            player = make_player(repo, f"{team['name']} Player {index}",
                email=f"{team['name'].lower()}{index}@example.org")
            register_approved(repo, int(player["id"]), int(team["id"]))


def team_form(repo: Repository, team: dict[str, Any],
              as_of: str = "2026-09-06") -> list[dict[str, Any]]:
    """Recent form rows for a team at ``as_of``."""
    return domain_standings.team_form(repo, int(team["id"]), as_of=as_of)


def check_summary(repo: Repository) -> dict[str, Any]:
    """Integrity check summary counts."""
    return domain_integrity.check_summary(repo)


def check_violations(repo: Repository) -> dict[str, int]:
    """Integrity violations keyed by check name."""
    return {str(row["check"]): int(row["violations"])
            for row in domain_integrity.run_checks(repo)}


def standings_on(repo: Repository, division_id: int, as_of: str) -> list[dict[str, Any]]:
    """League table for a division id at ``as_of``."""
    return domain_standings.standings(repo, division_id, as_of=as_of)


def record_payment(repo: Repository, amount_cents: int, *,
                   received_on: str, **kwargs: Any) -> dict[str, Any]:
    """Record a payment with the shared actor/clock."""
    return domain_payments.record_payment(repo, received_on=received_on, amount_cents=amount_cents,
        actor=ACTOR, at=AT, **kwargs)


def reverse_payment(repo: Repository, payment: dict[str, Any], *,
                    reason: str, as_of: str) -> dict[str, Any]:
    """Reverse a payment with the shared actor/clock."""
    return _row_call(domain_payments.reverse_payment, repo, payment, reason=reason, as_of=as_of)


def issue_credit_note(repo: Repository, invoice: dict[str, Any], *,
                      amount_cents: int, issued_on: str, reason: str) -> dict[str, Any]:
    """Issue a credit note with the shared actor/clock."""
    return _row_call(domain_payments.issue_credit_note, repo, invoice,
                     amount_cents=amount_cents, issued_on=issued_on, reason=reason)


def arrears(repo: Repository, as_of: str) -> list[dict[str, Any]]:
    """Overdue invoice rows at ``as_of``."""
    return domain_payments.arrears(repo, as_of=as_of)


def team_statement(repo: Repository, setup: dict[str, Any],
                   as_of: str = "2026-09-20") -> dict[str, Any]:
    """Statement for the first setup team in the setup season."""
    return domain_payments.team_statement(repo, int(setup["teams"][0]["id"]),
        season_id=int(setup["season"]["id"]), as_of=as_of)


def allocate_payment(repo: Repository, payment: dict[str, Any], as_of: str) -> list[dict[str, Any]]:
    """Allocate a payment's remaining balance at ``as_of``."""
    return _row_call(domain_payments.allocate_payment, repo, payment, as_of=as_of)


def decide_award(repo: Repository, award: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Decide an award on 2027-05-30 unless overridden, shared actor."""
    args: dict[str, Any] = {"awarded_on": "2027-05-30", "actor": ACTOR, "at": AT}
    return domain_workflows.decide_award(repo, int(award["id"]), **{**args, **overrides})


def shortlist_award(repo: Repository, award: dict[str, Any]) -> dict[str, Any]:
    """Shortlist a nominated award, shared actor/clock."""
    return _row_call(domain_workflows.shortlist_award, repo, award)


def overdue_tasks(repo: Repository, as_of: str) -> list[dict[str, Any]]:
    """Open tasks past due at ``as_of``."""
    return domain_workflows.overdue_tasks(repo, as_of=as_of)


def complete_task(repo: Repository, task: dict[str, Any]) -> dict[str, Any]:
    """Complete an open task, shared actor/clock."""
    return _row_call(domain_workflows.complete_task, repo, task)


def booking_conflicts(repo: Repository, setup: dict[str, Any], **overrides: Any) -> list[str]:
    """Booking conflicts for the setup venue, 2026-09-05 16:30-18:00."""
    return _defaults_call(domain_bookings.booking_conflicts, repo, {"venue_id":
        int(setup["venue"]["id"]), "pitch": 1, "booked_on": "2026-09-05", "starts_at": "16:30",
        "ends_at": "18:00"}, overrides)


def players_without_clearance(repo: Repository, setup: dict[str, Any],
                              as_of: str = "2026-09-05") -> list[dict[str, Any]]:
    """Approved players without covering clearance in the setup season."""
    return domain_compliance.players_without_clearance(
        repo, season_id=int(setup["season"]["id"]), as_of=as_of)


def season_facts(repo: Repository, season_id: int) -> Any:
    """Stored season facts for the phase guards."""
    return domain_season.season_facts(repo, season_id)


def season_phase(repo: Repository, season_id: int, as_of: str = "2026-09-05") -> dict[str, Any]:
    """Phase view at ``as_of``."""
    return domain_season.season_phase(repo, season_id, as_of=as_of)


def stored_row(repo: Repository, entity: str, row: dict[str, Any]) -> dict[str, Any]:
    """Re-read a stored row by entity and its id."""
    return repo.get(entity, int(row["id"]))


def eligibility_reasons(repo: Repository, player: dict[str, Any],
                        team: dict[str, Any], on: str) -> list[str]:
    """Eligibility blockers for player/team rows at an ISO date."""
    return domain_eligibility.eligibility_reasons(repo, player_id=int(player["id"]),
        team_id=int(team["id"]), on=parse_date(on))


def played_division(repo: Repository, team_names: tuple[str, ...] = ("Alpha", "Beta", "Gamma",
                                                   "Delta")) -> dict[str, Any]:
    """Round-robin division where earlier-named teams beat later ones."""
    setup = league_setup(repo, team_names)
    strength = {int(team["id"]): len(team_names) - index
                for index, team in enumerate(setup["teams"])}
    for played_fixture in round_robin(repo, setup):
        record_result(repo, played_fixture, strength[int(played_fixture["home_team_id"])],
                      strength[int(played_fixture["away_team_id"])],
                      recorded_on=str(played_fixture["scheduled_on"]))
    return setup


def make_bracket(repo: Repository, setup: dict[str, Any], *,
                 name: str = "Championship", seeds: int = 4, **overrides: Any) -> dict[str, Any]:
    """Playoff bracket over the setup division, shared actor/clock."""
    return domain_playoffs.create_bracket(repo, division_id=int(setup["division"]["id"]),
        name=name, seeds=seeds, actor=ACTOR, at=AT, **overrides)


def seed_bracket(repo: Repository, bracket: dict[str, Any],
                 as_of: str = "2026-10-01") -> list[dict[str, Any]]:
    """Seed a bracket from standings at ``as_of``, shared actor/clock."""
    return _row_call(domain_playoffs.seed_bracket, repo, bracket, as_of=as_of)


def bracket_rows(repo: Repository, bracket: dict[str, Any], *, round_name: str | None = None,
                 status: str | None = None) -> list[dict[str, Any]]:
    """Bracket view rows, optionally narrowed to one round or status."""
    rows = domain_playoffs.bracket_view(repo, int(bracket["id"]))
    return [row for row in rows
            if (round_name is None or row["round_name"] == round_name)
            and (status is None or row["status"] == status)]


def slot_winner(repo: Repository, slot: dict[str, Any], team: dict[str, Any]) -> dict[str, Any]:
    """Decide a bracket slot for ``team`` with the shared actor/clock."""
    return domain_playoffs.record_slot_winner(repo, int(slot["id"] if "id" in slot else
        slot["slot_id"]), winner_team_id=int(team["id"]), actor=ACTOR, at=AT)


def seeded_playoff(repo: Repository, *, name: str = "Championship",
                   **bracket_overrides: Any) -> tuple[dict[str, Any], dict[str, Any],
                                                       list[dict[str, Any]]]:
    """Played division plus seeded bracket and its first-round slots."""
    setup = played_division(repo)
    bracket = make_bracket(repo, setup, name=name, **bracket_overrides)
    return setup, bracket, seed_bracket(repo, bracket)


def record_tie(repo: Repository, slot: dict[str, Any], **scores: int) -> dict[str, Any]:
    """Record a bracket tie score line with the shared actor/clock."""
    slot_id = slot["slot_id"] if "slot_id" in slot else slot["id"]
    return playoff_ties.record_tie(repo, int(slot_id), actor=ACTOR, at=AT, **scores)


def fee_schedule(repo: Repository, setup: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """Active team fee schedule: 100.01 over 3 instalments, 5% late fee."""
    payload: dict[str, Any] = {"season_id": setup["season"]["id"], "name": "Team entry",
        "amount_cents": 10001, "due_days": 14, "instalments": 3, "late_fee_basis_points": 500}
    return repo.create("fee-schedule", {**payload, **overrides},
                       actor=ACTOR, at=AT, status="active")


def team_fees(repo: Repository, schedule: dict[str, Any],
              issued_on: str = "2026-08-01") -> list[dict[str, Any]]:
    """Generate team fee invoices with the shared actor/clock."""
    return domain_fees.generate_team_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on=issued_on, actor=ACTOR, at=AT)


def player_fees(repo: Repository, schedule: dict[str, Any],
                issued_on: str = "2026-08-01") -> list[dict[str, Any]]:
    """Generate player fee invoices with the shared actor/clock."""
    return domain_fees.generate_player_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on=issued_on, actor=ACTOR, at=AT)


def issued_invoice(repo: Repository, setup: dict[str, Any], amount: int,
                   due: str, **overrides: Any) -> dict[str, Any]:
    """Issued Alpha invoice for ``amount`` cents due on ``due``."""
    args: dict[str, Any] = {"season_id": int(setup["season"]["id"]),
        "team_id": int(setup["teams"][0]["id"]), "issued_on": "2026-08-01",
        "due_on": due, "description": f"Invoice {amount}", "actor": ACTOR, "at": AT}
    invoice = domain_fees.create_invoice(repo, **{**args, **overrides})
    domain_fees.add_invoice_line(repo, int(invoice["id"]), description="Fee", quantity=1,
        unit_cents=amount, actor=ACTOR, at=AT)
    return domain_fees.issue_invoice(
        repo, int(invoice["id"]), actor=ACTOR, at=AT, as_of="2026-08-01")


def team_payment(repo: Repository, setup: dict[str, Any], amount: int,
                 **overrides: Any) -> dict[str, Any]:
    """Record an Alpha payment on 2026-08-10, shared actor/clock."""
    return _defaults_call(domain_payments.record_payment, repo, {"received_on": "2026-08-10",
        "amount_cents": amount, "team_id": int(setup["teams"][0]["id"]),}, overrides)


def late_fees(repo: Repository, as_of: str) -> list[dict[str, Any]]:
    """Apply monthly late fees at ``as_of``, shared actor/clock."""
    return domain_payments.apply_late_fees(repo, as_of=as_of, actor=ACTOR, at=AT)


def make_official(repo: Repository, name: str = "Ref One", **overrides: Any) -> dict[str, Any]:
    """Active level-6 official unless overridden (status lifts out)."""
    payload: dict[str, Any] = {"full_name": name, "qualification_level": 6, **overrides}
    return repo.create("official", payload, actor=ACTOR, at=AT,
                       status=payload.pop("status", "active"))


def complete_playoff(repo: Repository, *, name: str = "Championship", winner_index: int = 0,
                     **bracket_overrides: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Seeded four-team bracket played out to a champion."""
    setup, bracket, semis = seeded_playoff(repo, name=name, **bracket_overrides)
    slot_winner(repo, semis[0], setup["teams"][0])
    final = slot_winner(repo, semis[1], setup["teams"][1])["advanced_to"]
    slot_winner(repo, final, setup["teams"][winner_index])
    return setup, bracket


def champion_award(repo: Repository, bracket: dict[str, Any], awarded_on: str = "2026-10-20",
                   **overrides: Any) -> dict[str, Any]:
    """Record the champion award with the shared actor/clock."""
    return _row_call(playoff_awards.record_champion_award, repo, bracket,
                     awarded_on=awarded_on, **overrides)


def ceremony_record(repo: Repository, bracket: dict[str, Any],
                    held_on: str = "2026-10-20", **overrides: Any) -> dict[str, Any]:
    """Record the honours ceremony with the shared actor/clock."""
    return _row_call(playoff_ceremony.record_ceremony, repo, bracket, held_on=held_on, **overrides)


def completion_view(repo: Repository, bracket: dict[str, Any],
                    as_of: str = "2026-10-20") -> dict[str, Any]:
    """Bracket completion picture at ``as_of``."""
    return playoff_ceremony.bracket_completion(repo, int(bracket["id"]), as_of=as_of)


def honours_roll(repo: Repository, setup: dict[str, Any],
                 as_of: str = "2026-10-31") -> dict[str, Any]:
    """Season honours roll for the setup season at ``as_of``."""
    return playoff_ceremony.season_honours_roll(repo, int(setup["season"]["id"]), as_of=as_of)


def bracket_summary(repo: Repository, bracket: dict[str, Any]) -> dict[str, Any]:
    """Summary view for a bracket row."""
    return playoff_summary.bracket_summary(repo, int(bracket["id"]))


def prorated_join(repo: Repository, schedule: dict[str, Any], *, joined_on: str = "2027-01-01",
                  issued_on: str = "2027-01-02", **party: Any) -> dict[str, Any]:
    """Prorate one joiner under a schedule with shared actor/clock."""
    return fees_joining.prorate_join_fee(repo, fee_schedule_id=int(schedule["id"]),
        joined_on=joined_on, issued_on=issued_on, actor=ACTOR, at=AT, **party)


def withdrawal_refund(repo: Repository, invoice: dict[str, Any], *,
                      withdrawn_on: str = "2027-01-01", refund_deadline_on: str = "2027-02-01",
                      **overrides: Any) -> dict[str, Any]:
    """Refund an invoice on withdrawal with shared actor/clock."""
    return _row_call(fees_refunds.refund_withdrawal, repo, invoice,
                     withdrawn_on=withdrawn_on, refund_deadline_on=refund_deadline_on, **overrides)


def tiered_late_fees(repo: Repository, as_of: str) -> list[dict[str, Any]]:
    """Apply tiered late fees at ``as_of`` with shared actor/clock."""
    return fees_late.apply_tiered_late_fees(repo, as_of=as_of, actor=ACTOR, at=AT)


def reschedule_invoice_plan(repo: Repository, invoice: dict[str, Any],
                            **overrides: Any) -> dict[str, Any]:
    """Reschedule a 3-instalment plan from 2026-09-01, shared defaults."""
    args: dict[str, Any] = {"count": 3, "first_due": "2026-09-01", "new_count": 4,
        "new_first_due": "2026-12-01", "as_of": "2026-11-15"}
    return fees_plans.reschedule_plan(repo, int(invoice["id"]), **{**args, **overrides})


def write_off_request(repo: Repository, invoice: dict[str, Any], *,
                      amount_cents: int = 4000, **overrides: Any) -> dict[str, Any]:
    """Open a write-off request with the shared actor/clock."""
    args = {"reason": "hardship", "requested_by": "treasurer",
            "requested_on": "2026-09-10", **overrides}
    return _row_call(writeoff_workflow.request_write_off, repo, invoice,
                     amount_cents=amount_cents, **args)


def write_off_decide(repo: Repository, request: dict[str, Any], *,
                     approve: bool = True, **overrides: Any) -> dict[str, Any]:
    """Decide a write-off request as a different officer by default."""
    args = {"decided_by": "chair", "decided_on": "2026-09-12", **overrides}
    return _row_call(writeoff_workflow.decide_write_off, repo, request, approve=approve, **args)


def settlement_for(repo: Repository, setup: dict[str, Any], *,
                   count: int = 3, **overrides: Any) -> dict[str, Any]:
    """Arrears settlement plan for Alpha at a fixed as-of."""
    args = {"count": count, "first_due": "2026-10-01", "as_of": "2026-09-15",
            "team_id": int(setup["teams"][0]["id"]), **overrides}
    return settlement_plan.arrears_settlement_plan(repo, **args)


def party_refund(repo: Repository, setup: dict[str, Any], amount: int,
                 **overrides: Any) -> dict[str, Any]:
    """Refund held money to Alpha through the waterfall."""
    args = {"amount_cents": amount, "refunded_on": "2026-09-20",
            "reason": "overpaid", "team_id": int(setup["teams"][0]["id"]), **overrides}
    return _defaults_call(refund_party.refund_party, repo, args, {})


def season_closeout(repo: Repository, setup: dict[str, Any],
                    as_of: str = "2026-10-01") -> dict[str, Any]:
    """Season fees closeout for a setup season."""
    return fees_closeout.season_fees_closeout(
        repo, season_id=int(setup["season"]["id"]), as_of=as_of)


def cli_run(db: str, *args: str, role: str = "admin") -> int:
    """Run one CLI verb as the secretary actor; return its exit code."""
    from seasonline.cli import run

    return run(["--db", db, "--actor", ACTOR, "--role", role, *args])


def cli_ok(capsys: Any, db: str, *args: str, role: str = "admin") -> str:
    """Run a verb expecting exit 0; return only its stdout."""
    capsys.readouterr()
    assert cli_run(db, *args, role=role) == 0, args
    return str(capsys.readouterr().out)


def cli_fails(capsys: Any, db: str, code: int, *args: str, role: str = "admin") -> str:
    """Run a verb expecting a refusal exit; return only its stderr."""
    capsys.readouterr()
    assert cli_run(db, *args, role=role) == code, args
    return str(capsys.readouterr().err)


def cli_json(capsys: Any, db: str, *args: str) -> Any:
    """Run a verb with --json and parse its payload."""
    import json

    return json.loads(cli_ok(capsys, db, "--json", *args))


def table_for(repo: Repository, setup: dict[str, Any],
              as_of: str = "2026-09-06") -> list[dict[str, Any]]:
    """Standings table for a setup division at an explicit date."""
    from seasonline import domain_standings

    return domain_standings.standings(repo, division_id(setup), as_of=as_of)


def offer_waitlist(repo: Repository, entry: dict[str, Any], offered_on: str,
                   **kwargs: Any) -> dict[str, Any]:
    """Offer a waitlist entry its place as the secretary actor."""
    from seasonline import domain_operations

    return domain_operations.offer_waitlist_place(
        repo, int(entry["id"]), offered_on=offered_on, actor=ACTOR, at=AT, **kwargs)


def reconcile_demo(repo: Repository) -> dict[str, Any]:
    """Repair derived totals as the secretary actor."""
    from seasonline.reconciliation import repair_derived

    return repair_derived(repo, actor=ACTOR, at=AT)


def board_refusals(prefix: str, board: Any, row: Any) -> None:
    """The three planning-board refusals, spelled once.

    Every judged board refuses empty rows, a negative declared
    count, and a floor outside basis-point range, each under its
    own prefixed code; spelling that trio per board let codes
    drift from the board prefix.
    """
    with refusal_batch(f"{prefix}_refusals") as case:
        case(f"{prefix}_no_rows", lambda: board(()))
        case(f"{prefix}_count_negative",
             lambda: board((row("probe", -1, 0),)))
        case(f"{prefix}_floor_range",
             lambda: board((row("probe", 10, 5),),
                           **{f"{prefix}_floor_bp": 10001}))
