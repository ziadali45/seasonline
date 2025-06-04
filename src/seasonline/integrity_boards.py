"""Season integrity boards: discipline, postponement, conflicts.

These judge whole-season stored patterns together -- where
discipline cases concentrate, which clubs' fixtures keep moving
or forfeiting, and whether conflict declarations cover the
officials actually appointed.  No betting or declaration row is
stored, so declaration coverage is a declared parameter echoed
in the board, never a register invented here.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.board_shapes import lower_median
from seasonline.errors import refuse_input_if as _board_bad
from seasonline.money import basis_points_of


class DisciplineFact(NamedTuple):
    """Stored discipline totals for one club or official."""

    disc_subject: str
    disc_cases: int
    disc_decided: int = 0
    disc_open: int = 0
    disc_points_deducted: int = 0
    disc_fine_cents: int = 0
    disc_fixtures: int = 0


class DisciplineLine(NamedTuple):
    """One subject's discipline load against the season median."""

    disc_subject: str
    disc_cases: int
    disc_decided: int
    disc_open: int
    disc_points_deducted: int
    disc_fine_cents: int
    disc_cases_per_fixture_bp: int | None
    disc_median_cases: int
    disc_share_basis_points: int
    disc_flags: tuple[str, ...]
    disc_verdict: str


def discipline_lines(facts: Sequence[DisciplineFact], *, min_cases: int = 3,
                     anomaly_bp: int = 20000, open_floor: int = 2
                     ) -> tuple[DisciplineLine, ...]:
    """Discipline anomaly per subject, heaviest case load first.

    An anomaly needs both the declared case floor and the
    declared multiple of the subjects' own median, so a league
    where every club carries cases is not flagged wholesale.
    Open-case backlog and deducted points flag separately: a
    subject can be routine on volume and still carry the
    season's unresolved or sanctioned tail.
    """
    _board_bad(not facts, "watch_discipline_empty",
               "at least one discipline fact is required")
    _board_bad(not 1 <= min_cases <= 100, "watch_discipline_floor",
               "discipline floor must lie in 1..100 cases")
    _board_bad(not 10000 <= anomaly_bp <= 100000, "watch_discipline_multiple",
               "anomaly multiple must lie in 10000..100000 basis points")
    _board_bad(not 1 <= open_floor <= 100, "watch_discipline_open",
               "open-case floor must lie in 1..100 cases")
    _board_bad(any(not row.disc_subject.strip() for row in facts),
               "watch_discipline_names", "discipline subjects must be named")
    _board_bad(len({row.disc_subject for row in facts}) != len(facts),
               "watch_discipline_duplicate", "discipline subjects must be unique")
    _board_bad(any(min(row.disc_cases, row.disc_decided, row.disc_open,
                       row.disc_points_deducted, row.disc_fine_cents,
                       row.disc_fixtures) < 0
                   or row.disc_decided + row.disc_open > row.disc_cases
                   for row in facts), "watch_discipline_counts",
               "discipline counts must be non-negative and within cases")
    median_cases = lower_median([row.disc_cases for row in facts]) or 0
    total_cases = sum(row.disc_cases for row in facts)
    found: list[DisciplineLine] = []
    for row in facts:
        discipline_flags: list[str] = []
        if row.disc_cases >= min_cases and median_cases \
                and row.disc_cases * 10000 >= median_cases * anomaly_bp \
                and row.disc_cases > median_cases:
            discipline_flags.append("case_anomaly")
        if row.disc_open >= open_floor:
            discipline_flags.append("open_backlog")
        if row.disc_points_deducted:
            discipline_flags.append("points_deducted")
        found.append(DisciplineLine(disc_subject=row.disc_subject,
            disc_cases=row.disc_cases, disc_decided=row.disc_decided,
            disc_open=row.disc_open, disc_points_deducted=row.disc_points_deducted,
            disc_fine_cents=row.disc_fine_cents,
            disc_cases_per_fixture_bp=(basis_points_of(row.disc_cases, row.disc_fixtures)
                                       if row.disc_fixtures else None),
            disc_median_cases=median_cases,
            disc_share_basis_points=basis_points_of(row.disc_cases, total_cases),
            disc_flags=tuple(discipline_flags),
            disc_verdict="flagged" if discipline_flags else "routine"))
    return tuple(sorted(found, key=lambda row: (-len(row.disc_flags), -row.disc_cases,
                                                -row.disc_fine_cents, row.disc_subject)))


class MovementFact(NamedTuple):
    """Stored fixture-movement totals for one club."""

    move_club: str
    move_fixtures: int
    move_postponed: int = 0
    move_forfeited: int = 0
    move_abandoned: int = 0
    move_moved: int = 0
    move_reason_missing: int = 0


class MovementLine(NamedTuple):
    """One club's postponement and forfeit pattern."""

    move_club: str
    move_fixtures: int
    move_postponed: int
    move_forfeited: int
    move_abandoned: int
    move_moved: int
    move_disrupted: int
    move_disruption_bp: int
    move_flags: tuple[str, ...]
    move_verdict: str


def movement_lines(facts: Sequence[MovementFact], *, min_disrupted: int = 2,
                   disruption_bp: int = 2500) -> tuple[MovementLine, ...]:
    """Postponement/forfeit pattern per club, most disrupted first.

    Disrupted counts postponed, forfeited and abandoned fixtures
    once each; a club movement_flags at both the declared count floor and
    share of its own fixtures, so a short cup run is not judged
    like a season.  A postponed fixture with no stored reason
    movement_flags separately -- the audit trail gap is the finding.
    """
    _board_bad(not facts, "watch_movement_empty", "at least one movement fact is required")
    _board_bad(not 1 <= min_disrupted <= 100, "watch_movement_floor",
               "disrupted floor must lie in 1..100 fixtures")
    _board_bad(not 1 <= disruption_bp <= 10000, "watch_movement_share",
               "disruption share must lie in 1..10000 basis points")
    _board_bad(any(not row.move_club.strip() for row in facts), "watch_movement_names",
               "movement clubs must be named")
    _board_bad(len({row.move_club for row in facts}) != len(facts),
               "watch_movement_duplicate", "movement clubs must be unique")
    _board_bad(any(min(row.move_fixtures, row.move_postponed, row.move_forfeited,
                       row.move_abandoned, row.move_moved,
                       row.move_reason_missing) < 0
                   or row.move_postponed + row.move_forfeited + row.move_abandoned
                   > row.move_fixtures or row.move_moved > row.move_fixtures
                   or row.move_reason_missing > row.move_postponed for row in facts),
               "watch_movement_counts",
               "movement counts must be non-negative and within fixtures")
    found: list[MovementLine] = []
    for row in facts:
        disrupted = row.move_postponed + row.move_forfeited + row.move_abandoned
        share = basis_points_of(disrupted, row.move_fixtures)
        movement_flags: list[str] = []
        if disrupted >= min_disrupted and share >= disruption_bp:
            movement_flags.append("disruption_pattern")
        if row.move_forfeited >= 2:
            movement_flags.append("repeat_forfeit")
        if row.move_reason_missing:
            movement_flags.append("postponement_reason_missing")
        found.append(MovementLine(move_club=row.move_club, move_fixtures=row.move_fixtures,
            move_postponed=row.move_postponed, move_forfeited=row.move_forfeited,
            move_abandoned=row.move_abandoned, move_moved=row.move_moved,
            move_disrupted=disrupted, move_disruption_bp=share,
            move_flags=tuple(movement_flags),
            move_verdict="flagged" if movement_flags else "routine"))
    return tuple(sorted(found, key=lambda row: (-len(row.move_flags),
        -row.move_disruption_bp, -row.move_disrupted, row.move_club)))


@dataclass(frozen=True, slots=True)
class ConflictFact:
    """One appointed official's stored affiliation facts."""

    conf_official_id: int
    conf_official: str
    conf_affiliated_club: str | None
    conf_appointments: int
    conf_affiliated_appointments: int = 0


@dataclass(frozen=True, slots=True)
class ConflictLine(ConflictFact):
    """One official's conflict-register line."""

    conf_flags: tuple[str, ...] = ()
    conf_verdict: str = "clear"


def conflict_lines(facts: Sequence[ConflictFact]) -> tuple[ConflictLine, ...]:
    """Conflict register audit per appointed official, flagged first.

    Affiliation is stored on the official row and assignment
    rules refuse affiliated appointments, so any affiliated
    appointment is drift.  Betting and interest declarations
    are not stored at all: this engine never marks an official
    declared or undeclared, and the adapter echoes the declared
    declaration count beside the panel size instead.
    """
    _board_bad(not facts, "watch_conflicts_empty", "at least one conflict fact is required")
    _board_bad(any(row.conf_official_id < 1 or not row.conf_official.strip()
                   for row in facts), "watch_conflict_names",
               "conflict officials must be named")
    _board_bad(len({row.conf_official_id for row in facts}) != len(facts),
               "watch_conflict_duplicate", "conflict officials must be unique")
    _board_bad(any(row.conf_appointments < 0 or row.conf_affiliated_appointments < 0
                   or row.conf_affiliated_appointments > row.conf_appointments
                   or (row.conf_affiliated_appointments
                       and not row.conf_affiliated_club) for row in facts),
               "watch_conflict_counts",
               "affiliated appointments need an affiliated club within appointments")
    found: list[ConflictLine] = []
    for row in facts:
        conflict_flags: list[str] = []
        if row.conf_affiliated_appointments:
            conflict_flags.append("affiliated_appointment")
        if row.conf_affiliated_club and row.conf_appointments:
            conflict_flags.append("affiliation_declared_on_row")
        found.append(ConflictLine(conf_official_id=row.conf_official_id,
            conf_official=row.conf_official,
            conf_affiliated_club=row.conf_affiliated_club,
            conf_appointments=row.conf_appointments,
            conf_affiliated_appointments=row.conf_affiliated_appointments,
            conf_flags=tuple(conflict_flags),
            conf_verdict="flagged" if row.conf_affiliated_appointments else "clear"))
    return tuple(sorted(found, key=lambda row: (
        -row.conf_affiliated_appointments, row.conf_affiliated_club is None,
        -row.conf_appointments, row.conf_official)))


def declaration_coverage(officials: int, declared: int) -> tuple[int, str]:
    """Declared declaration coverage in basis points and verdict.

    ``declared`` is the operator's count of declarations held
    outside the system; coverage above the panel is reported
    as excess, never silently capped to a clean hundred.
    """
    _board_bad(officials < 1, "watch_declaration_panel",
               "declaration coverage needs at least one official")
    _board_bad(declared < 0, "watch_declaration_count",
               "declared declarations must not be negative")
    coverage = basis_points_of(declared, officials)
    verdict = ("excess_declarations" if declared > officials else
               "complete" if declared == officials else
               "partial" if declared else "none_declared")
    return coverage, verdict
