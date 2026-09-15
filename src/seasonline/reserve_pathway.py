"""Dual registration and reserve call-up limits for youth players.

Pure functions over caller-supplied appearance counts.  A youth
player may be dual-registered with a senior side of the same club,
but the pathway is a bridge, not a second career: combined
appearances are capped, and once senior appearances dominate the
player must register senior-only.  Reserve call-ups work the same
way from the other side -- a reserve may cover the senior side a
handful of times before the club must register them senior, so
the board names who is one appearance from that line.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.board_shapes import verdict_count
from seasonline.errors import refuse_input_if as _dual_bad
from seasonline.errors import refuse_range
from seasonline.money import basis_points_of


class ReservepathEntry(NamedTuple):
    """One dual-registered player and where their appearances fell."""

    reservepath_player_id: int
    reservepath_name: str
    reservepath_youth_team: str
    reservepath_senior_team: str
    reservepath_youth_appearances: int
    reservepath_senior_appearances: int
    reservepath_consent_recorded: bool = True


class ReservepathLine(NamedTuple):
    """Dual-registration verdict, blockers in rule order."""

    reservepath_line_player_id: int
    reservepath_line_name: str
    reservepath_line_combined: int
    reservepath_line_senior_basis_points: int
    reservepath_line_blockers: tuple[str, ...]
    reservepath_line_status: str


class ReservepathBoard(NamedTuple):
    """Every dual registration judged at the same caps."""

    reservepath_lines: tuple[ReservepathLine, ...]
    reservepath_clear: int
    reservepath_blocked: int
    reservepath_clear_basis_points: int


def _checked_dual(entries: Sequence[ReservepathEntry]) -> tuple[ReservepathEntry, ...]:
    """Entries as supplied, refusing blanks, duplicates, negatives."""
    _dual_bad(not entries, "reservepath_entries_empty",
              "at least one dual registration is required")
    _dual_bad(any(entry.reservepath_player_id < 1 for entry in entries),
              "reservepath_player_id", "dual player id must be positive")
    _dual_bad(any(not entry.reservepath_name.strip() for entry in entries),
              "reservepath_player_name", "dual player name must be non-blank")
    _dual_bad(any(not entry.reservepath_youth_team.strip()
                  or not entry.reservepath_senior_team.strip() for entry in entries),
              "reservepath_team_name", "youth and senior team names must be non-blank")
    _dual_bad(any(entry.reservepath_youth_appearances < 0
                  or entry.reservepath_senior_appearances < 0 for entry in entries),
              "reservepath_appearances", "appearances must not be negative")
    reservepath_ids = [entry.reservepath_player_id for entry in entries]
    _dual_bad(len(set(reservepath_ids)) != len(reservepath_ids), "reservepath_player_duplicate",
              "a player is dual-registered at most once")
    return (*entries,)


def reservepath_registration_board(entries: Sequence[ReservepathEntry], *,
                            combined_cap: int = 30,
                            senior_share_cap_bp: int = 6000) -> ReservepathBoard:
    """Judge dual registrations against combined and senior-share caps.

    Blockers accumulate in rule order -- same team both sides,
    missing consent, combined appearances over the cap, senior
    share over its cap -- so a club hears every reason at once.
    The senior share is basis points of combined appearances,
    floored once; a player with no appearances yet is clear at
    zero rather than refused for a share that does not exist.
    """
    refuse_range(combined_cap, 1, 80, 'reservepath_combined_cap', 'combined appearance cap')
    refuse_range(senior_share_cap_bp, 0, 10000,
                 'reservepath_senior_share_cap', 'senior share cap', ' basis points')
    lines: list[ReservepathLine] = []
    for reservepath_entry in _checked_dual(entries):
        combined = (reservepath_entry.reservepath_youth_appearances
                    + reservepath_entry.reservepath_senior_appearances)
        senior_bp = basis_points_of(reservepath_entry.reservepath_senior_appearances, combined)
        reservepath_blockers: list[str] = []
        if reservepath_entry.reservepath_youth_team == reservepath_entry.reservepath_senior_team:
            reservepath_blockers.append(f"same_team:{reservepath_entry.reservepath_youth_team}")
        if not reservepath_entry.reservepath_consent_recorded:
            reservepath_blockers.append("consent_missing")
        if combined > combined_cap:
            reservepath_blockers.append(f"combined_over_cap:{combined}/{combined_cap}")
        if senior_bp > senior_share_cap_bp:
            reservepath_blockers.append(
                f"senior_share_over_cap:{senior_bp}/{senior_share_cap_bp}")
        lines.append(ReservepathLine(
            reservepath_line_player_id=reservepath_entry.reservepath_player_id,
            reservepath_line_name=reservepath_entry.reservepath_name,
            reservepath_line_combined=combined,
            reservepath_line_senior_basis_points=senior_bp,
            reservepath_line_blockers=tuple(reservepath_blockers),
            reservepath_line_status="blocked" if reservepath_blockers else "clear"))
    clear = verdict_count(lines, "reservepath_line_status", "clear")
    return ReservepathBoard(reservepath_lines=tuple(lines), reservepath_clear=clear,
                     reservepath_blocked=len(lines) - clear,
                     reservepath_clear_basis_points=basis_points_of(clear, len(lines)))


class CallUpEntry(NamedTuple):
    """One reserve player and their senior call-up appearances."""

    callup_player_id: int
    callup_name: str
    callup_reserve_appearances: int
    callup_senior_appearances: int
    callup_senior_registered: bool = False


class CallUpLine(NamedTuple):
    """Call-up verdict: how much senior cover remains before the cap."""

    callup_line_player_id: int
    callup_line_name: str
    callup_line_senior_appearances: int
    callup_line_remaining: int
    callup_line_status: str


class CallUpBoard(NamedTuple):
    """Reserve squad judged at one senior-appearance cap."""

    callup_lines: tuple[CallUpLine, ...]
    callup_within_cap: int
    callup_at_cap: int
    callup_over_cap: int
    callup_registered: int


def reserve_callup_board(entries: Sequence[CallUpEntry], *,
                         senior_cap: int = 5) -> CallUpBoard:
    """Judge reserve call-ups against the senior-appearance cap.

    A reserve may make ``senior_cap`` senior appearances; the next
    one requires senior registration first.  Statuses partition
    the squad: ``within_cap`` with cover remaining, ``at_cap``
    (one more appearance needs registration), ``over_cap`` for an
    unregistered player already past the line, and ``registered``
    for players the club has already moved up, whose remaining
    cover is reported as zero because the cap no longer binds.
    """
    refuse_range(senior_cap, 1, 30, 'callup_senior_cap', 'senior call-up cap')
    _dual_bad(not entries, "callup_entries_empty",
              "at least one reserve player is required")
    _dual_bad(any(callup_entry.callup_player_id < 1 for callup_entry in entries),
              "callup_player_id", "call-up player id must be positive")
    _dual_bad(any(not callup_entry.callup_name.strip() for callup_entry in entries),
              "callup_player_name", "call-up player name must be non-blank")
    _dual_bad(any(callup_entry.callup_reserve_appearances < 0
                  or callup_entry.callup_senior_appearances < 0 for callup_entry in entries),
              "callup_appearances", "appearances must not be negative")
    callup_ids = [callup_entry.callup_player_id for callup_entry in entries]
    _dual_bad(len(set(callup_ids)) != len(callup_ids), "callup_player_duplicate",
              "a reserve player appears once on a call-up board")
    lines: list[CallUpLine] = []
    for callup_entry in entries:
        senior = callup_entry.callup_senior_appearances
        status, remaining = "within_cap", senior_cap - senior
        if callup_entry.callup_senior_registered:
            status, remaining = "registered", 0
        elif senior > senior_cap:
            status, remaining = "over_cap", 0
        elif senior == senior_cap:
            status, remaining = "at_cap", 0
        lines.append(CallUpLine(
            callup_line_player_id=callup_entry.callup_player_id,
            callup_line_name=callup_entry.callup_name,
            callup_line_senior_appearances=senior,
            callup_line_remaining=remaining, callup_line_status=status))
    tallies = {name: verdict_count(lines, "callup_line_status", name)
               for name in ("within_cap", "at_cap", "over_cap", "registered")}
    return CallUpBoard(callup_lines=tuple(lines),
                       callup_within_cap=tallies["within_cap"],
                       callup_at_cap=tallies["at_cap"],
                       callup_over_cap=tallies["over_cap"],
                       callup_registered=tallies["registered"])
