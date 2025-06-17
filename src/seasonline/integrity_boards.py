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
from dataclasses import dataclass as _conflict_dc
from dataclasses import dataclass as _discipline_dc
from dataclasses import dataclass as _movement_dc

from seasonline.board_shapes import lower_median
from seasonline.errors import refuse_input_if as _board_bad
from seasonline.money import basis_points_of


@_discipline_dc(frozen=True, slots=True)
class DisciplineFact:
    """Stored discipline totals for one club or official."""

    disc_subject: str
    disc_cases: int
    disc_decided: int = 0
    disc_open: int = 0
    disc_points_deducted: int = 0
    disc_fine_cents: int = 0
    disc_fixtures: int = 0


@_discipline_dc(frozen=True, slots=True)
class DisciplineLine(DisciplineFact):
    """One subject's discipline load against the season median."""

    disc_cases_per_fixture_bp: int | None = None
    disc_median_cases: int = 0
    disc_share_basis_points: int = 0
    disc_decided_bp: int = 0
    disc_open_bp: int = 0
    disc_fine_per_case_cents: int | None = None
    disc_flags: tuple[str, ...] = ()
    disc_verdict: str = "routine"


def discipline_lines(facts: Sequence[DisciplineFact], *, min_cases: int = 3,
                     anomaly_bp: int = 20000, open_floor: int = 2,
                     fine_floor_cents: int = 50000
                     ) -> tuple[DisciplineLine, ...]:
    """Discipline anomaly per subject, heaviest case load first.

    An anomaly needs both the declared case floor and the
    declared multiple of the subjects' own median, so a league
    where every club carries cases is not flagged wholesale.
    Open-case backlog, deducted points and a fine total at the
    declared floor flag separately: a subject can be routine on
    volume and still carry the season's unresolved, sanctioned
    or heavily fined tail.  Decided/open shares and the exact
    fine per case ride beside the flags so the board reader
    never re-derives them from the counts.
    """
    _board_bad(not facts, "watch_discipline_empty",
               "at least one discipline fact is required")
    _board_bad(not 1 <= min_cases <= 100, "watch_discipline_floor",
               "discipline floor must lie in 1..100 cases")
    _board_bad(not 10000 <= anomaly_bp <= 100000, "watch_discipline_multiple",
               "anomaly multiple must lie in 10000..100000 basis points")
    _board_bad(not 1 <= open_floor <= 100, "watch_discipline_open",
               "open-case floor must lie in 1..100 cases")
    _board_bad(not 0 <= fine_floor_cents <= 100000000, "watch_discipline_fine",
               "fine floor must lie in 0..100000000 cents")
    _board_bad(any(not subject.disc_subject.strip() for subject in facts),
               "watch_discipline_names", "discipline subjects must be named")
    _board_bad(len({subject.disc_subject for subject in facts}) != len(facts),
               "watch_discipline_duplicate", "discipline subjects must be unique")
    _board_bad(any(min(subject.disc_cases, subject.disc_decided, subject.disc_open,
                       subject.disc_points_deducted, subject.disc_fine_cents,
                       subject.disc_fixtures) < 0
                   or subject.disc_decided + subject.disc_open > subject.disc_cases
                   for subject in facts), "watch_discipline_counts",
               "discipline counts must be non-negative and within cases")
    median_cases = lower_median([subject.disc_cases for subject in facts]) or 0
    total_cases = sum(subject.disc_cases for subject in facts)
    found: list[DisciplineLine] = []
    for subject in facts:
        discipline_flags: list[str] = []
        if subject.disc_cases >= min_cases and median_cases \
                and subject.disc_cases * 10000 >= median_cases * anomaly_bp \
                and subject.disc_cases > median_cases:
            discipline_flags.append("case_anomaly")
        if subject.disc_open >= open_floor:
            discipline_flags.append("open_backlog")
        if subject.disc_points_deducted:
            discipline_flags.append("points_deducted")
        if fine_floor_cents and subject.disc_fine_cents >= fine_floor_cents:
            discipline_flags.append("fine_heavy")
        found.append(DisciplineLine(disc_subject=subject.disc_subject,
            disc_cases=subject.disc_cases, disc_decided=subject.disc_decided,
            disc_open=subject.disc_open, disc_points_deducted=subject.disc_points_deducted,
            disc_fine_cents=subject.disc_fine_cents,
            disc_cases_per_fixture_bp=(basis_points_of(subject.disc_cases, subject.disc_fixtures)
                                       if subject.disc_fixtures else None),
            disc_fixtures=subject.disc_fixtures, disc_median_cases=median_cases,
            disc_share_basis_points=basis_points_of(subject.disc_cases, total_cases),
            disc_decided_bp=basis_points_of(subject.disc_decided, subject.disc_cases),
            disc_open_bp=basis_points_of(subject.disc_open, subject.disc_cases),
            disc_fine_per_case_cents=(subject.disc_fine_cents // subject.disc_cases
                                      if subject.disc_cases else None),
            disc_flags=tuple(discipline_flags),
            disc_verdict="flagged" if discipline_flags else "routine"))
    return tuple(sorted(found, key=lambda subject: (-len(subject.disc_flags), -subject.disc_cases,
                                                -subject.disc_fine_cents, subject.disc_subject)))


@_movement_dc(frozen=True, slots=True)
class MovementFact:
    """Stored fixture-movement totals for one club."""

    move_club: str
    move_fixtures: int
    move_postponed: int = 0
    move_forfeited: int = 0
    move_abandoned: int = 0
    move_moved: int = 0
    move_reason_missing: int = 0


@_movement_dc(frozen=True, slots=True)
class MovementLine(MovementFact):
    """One club's postponement and forfeit pattern."""

    move_disrupted: int = 0
    move_disruption_bp: int = 0
    move_postponed_bp: int = 0
    move_forfeited_bp: int = 0
    move_reason_missing_bp: int | None = None
    move_flags: tuple[str, ...] = ()
    move_verdict: str = "routine"


def movement_lines(facts: Sequence[MovementFact], *, min_disrupted: int = 2,
                   disruption_bp: int = 2500) -> tuple[MovementLine, ...]:
    """Postponement/forfeit pattern per club, most disrupted first.

    Disrupted counts postponed, forfeited and abandoned fixtures
    once each; a club movement_flags at both the declared count floor and
    share of its own fixtures, so a short cup run is not judged
    like a season.  A postponed fixture with no stored reason
    flags separately -- the audit trail gap is the finding --
    and any abandoned fixture flags on its own, because a match
    that started and did not finish is never routine movement.
    Postponed, forfeited and reason-missing shares are exact
    basis points beside the disrupted share.
    """
    _board_bad(not facts, "watch_movement_empty", "at least one movement fact is required")
    _board_bad(not 1 <= min_disrupted <= 100, "watch_movement_floor",
               "disrupted floor must lie in 1..100 fixtures")
    _board_bad(not 1 <= disruption_bp <= 10000, "watch_movement_share",
               "disruption share must lie in 1..10000 basis points")
    _board_bad(any(not club.move_club.strip() for club in facts), "watch_movement_names",
               "movement clubs must be named")
    _board_bad(len({club.move_club for club in facts}) != len(facts),
               "watch_movement_duplicate", "movement clubs must be unique")
    _board_bad(any(min(club.move_fixtures, club.move_postponed, club.move_forfeited,
                       club.move_abandoned, club.move_moved,
                       club.move_reason_missing) < 0
                   or club.move_postponed + club.move_forfeited + club.move_abandoned
                   > club.move_fixtures or club.move_moved > club.move_fixtures
                   or club.move_reason_missing > club.move_postponed for club in facts),
               "watch_movement_counts",
               "movement counts must be non-negative and within fixtures")
    found: list[MovementLine] = []
    for club in facts:
        disrupted = club.move_postponed + club.move_forfeited + club.move_abandoned
        share = basis_points_of(disrupted, club.move_fixtures)
        movement_flags: list[str] = []
        if disrupted >= min_disrupted and share >= disruption_bp:
            movement_flags.append("disruption_pattern")
        if club.move_forfeited >= 2:
            movement_flags.append("repeat_forfeit")
        if club.move_reason_missing:
            movement_flags.append("postponement_reason_missing")
        if club.move_abandoned:
            movement_flags.append("abandoned_fixture")
        found.append(MovementLine(move_club=club.move_club, move_fixtures=club.move_fixtures,
            move_postponed=club.move_postponed, move_forfeited=club.move_forfeited,
            move_abandoned=club.move_abandoned, move_moved=club.move_moved,
            move_reason_missing=club.move_reason_missing,
            move_disrupted=disrupted, move_disruption_bp=share,
            move_postponed_bp=basis_points_of(club.move_postponed, club.move_fixtures),
            move_forfeited_bp=basis_points_of(club.move_forfeited, club.move_fixtures),
            move_reason_missing_bp=(basis_points_of(club.move_reason_missing,
                                                    club.move_postponed)
                                    if club.move_postponed else None),
            move_flags=tuple(movement_flags),
            move_verdict="flagged" if movement_flags else "routine"))
    return tuple(sorted(found, key=lambda club: (-len(club.move_flags),
        -club.move_disruption_bp, -club.move_disrupted, club.move_club)))


@_conflict_dc(frozen=True, slots=True)
class ConflictFact:
    """One appointed official's stored affiliation facts."""

    conf_official_id: int
    conf_official: str
    conf_affiliated_club: str | None
    conf_appointments: int
    conf_affiliated_appointments: int = 0


@_conflict_dc(frozen=True, slots=True)
class ConflictLine(ConflictFact):
    """One official's conflict-register line."""

    conf_affiliated_share_bp: int = 0
    conf_flags: tuple[str, ...] = ()
    conf_verdict: str = "clear"


def conflict_lines(facts: Sequence[ConflictFact]) -> tuple[ConflictLine, ...]:
    """Conflict register audit per appointed official, flagged first.

    Affiliation is stored on the official row and assignment
    rules refuse affiliated appointments, so any affiliated
    appointment is drift.  Betting and interest declarations
    are not stored at all: this engine never marks an official
    declared or undeclared, and the adapter echoes the declared
    declaration count beside the panel size instead.  An official
    whose affiliated appointments are the majority of their
    season flags separately from a single drifted appointment,
    with the exact affiliated share beside the flags.
    """
    _board_bad(not facts, "watch_conflicts_empty", "at least one conflict fact is required")
    _board_bad(any(official.conf_official_id < 1 or not official.conf_official.strip()
                   for official in facts), "watch_conflict_names",
               "conflict officials must be named")
    _board_bad(len({official.conf_official_id for official in facts}) != len(facts),
               "watch_conflict_duplicate", "conflict officials must be unique")
    _board_bad(any(official.conf_appointments < 0 or official.conf_affiliated_appointments < 0
                   or official.conf_affiliated_appointments > official.conf_appointments
                   or (official.conf_affiliated_appointments
                       and not official.conf_affiliated_club) for official in facts),
               "watch_conflict_counts",
               "affiliated appointments need an affiliated club within appointments")
    found: list[ConflictLine] = []
    for official in facts:
        conflict_flags: list[str] = []
        if official.conf_affiliated_appointments:
            conflict_flags.append("affiliated_appointment")
        if official.conf_affiliated_club and official.conf_appointments:
            conflict_flags.append("affiliation_declared_on_row")
        if official.conf_affiliated_appointments * 2 > official.conf_appointments:
            conflict_flags.append("affiliated_majority")
        found.append(ConflictLine(conf_official_id=official.conf_official_id,
            conf_official=official.conf_official,
            conf_affiliated_club=official.conf_affiliated_club,
            conf_appointments=official.conf_appointments,
            conf_affiliated_appointments=official.conf_affiliated_appointments,
            conf_affiliated_share_bp=basis_points_of(
                official.conf_affiliated_appointments, official.conf_appointments),
            conf_flags=tuple(conflict_flags),
            conf_verdict="flagged" if official.conf_affiliated_appointments else "clear"))
    return tuple(sorted(found, key=lambda official: (
        -official.conf_affiliated_appointments, official.conf_affiliated_club is None,
        -official.conf_appointments, official.conf_official)))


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
