"""Team-sheet shape and kickoff lineup eligibility, as pure verdicts.

A sheet names starters, substitutes and a captain for one fixture.
Shape rules (counts, duplicates, formation arithmetic) are judged here
over plain values; whether each named player may actually play at
kickoff -- approved registration, no active suspension, valid medical
clearance, inside the eligibility window -- is judged from facts the
adapter reads, so the verdict logic never touches storage and every
boundary is exact and testable without a database.
"""

from dataclasses import dataclass as _sheet_dc

from seasonline.errors import refuse_input_if as _sheet_refuse


@_sheet_dc(frozen=True, slots=True)
class SheetLimits:
    min_starters: int  # division roster minimum, at least one
    max_starters: int  # eleven in the full game, fewer in small-sided
    max_bench: int  # substitutes named, zero allowed


class _BlockerVerdict:
    """Shared verdict surface: ok exactly when no blocker was recorded."""

    blockers: tuple

    @property
    def ok(self) -> bool:
        return not self.blockers


@_sheet_dc(slots=True, frozen=True)
class SheetShape(_BlockerVerdict):
    starters: tuple[int, ...]
    substitutes: tuple[int, ...]
    captain_id: int | None
    formation: str | None
    blockers: tuple[str, ...]  # stable codes, declaration order

    @property
    def squad_size(self) -> int:
        return len(self.starters) + len(self.substitutes)


def parse_player_ids(text: str | None, *, field: str) -> tuple[int, ...]:
    """Parse a comma-separated player id list; blank means nobody named.

    Ids must be positive integers; anything else is unusable input with
    a stable code, never silently dropped or coerced, because a sheet
    that quietly loses a player fields the wrong team.
    """
    if text is None or not text.strip():
        return ()
    parsed: list[int] = []
    for chunk in text.split(","):
        token = chunk.strip()
        _sheet_refuse(not token.isdigit() or int(token) <= 0,
                      f"sheet_{field}_invalid",
                      f"{field} entry {chunk!r} is not a positive player id")
        parsed.append(int(token))
    return tuple(parsed)


def format_player_ids(player_ids: tuple[int, ...]) -> str:
    """Canonical storage spelling for a parsed id list."""
    return ",".join(str(player_id) for player_id in player_ids)


def formation_lines(formation: str) -> tuple[int, ...]:
    """Outfield lines of a formation like ``4-4-2`` (goalkeeper excluded).

    Two to five lines, each one to six players; malformed shapes refuse
    typed instead of being guessed at.
    """
    parts = formation.strip().split("-")
    _sheet_refuse(not 2 <= len(parts) <= 5, "sheet_formation_invalid",
                  f"formation {formation!r} needs two to five lines")
    lines: list[int] = []
    for part in parts:
        _sheet_refuse(not part.isdigit() or not 1 <= int(part) <= 6,
                      "sheet_formation_invalid",
                      f"formation line {part!r} is not one to six players")
        lines.append(int(part))
    return tuple(lines)


def validate_sheet_shape(starters: tuple[int, ...],
                         substitutes: tuple[int, ...],
                         captain_id: int | None,
                         formation: str | None,
                         limits: SheetLimits) -> SheetShape:
    """Every shape blocker for a proposed sheet, in declaration order.

    Counts are judged against the division limits, a player may be
    named once across starters and bench, the captain must start, and
    a declared formation must account for every starter bar the
    goalkeeper.  Nothing fails fast: a secretary fixing one blocker
    sees the rest in the same verdict.
    """
    _sheet_refuse(limits.min_starters < 1, "sheet_limits_invalid",
                  "min_starters must be at least one")
    _sheet_refuse(limits.max_starters < limits.min_starters,
                  "sheet_limits_invalid", "max_starters below min_starters")
    _sheet_refuse(limits.max_bench < 0, "sheet_limits_invalid",
                  "max_bench must not be negative")
    blockers: list[str] = []
    if len(starters) < limits.min_starters:
        blockers.append(
            f"starters_short:{len(starters)}<{limits.min_starters}")
    if len(starters) > limits.max_starters:
        blockers.append(
            f"starters_over:{len(starters)}>{limits.max_starters}")
    if len(substitutes) > limits.max_bench:
        blockers.append(f"bench_over:{len(substitutes)}>{limits.max_bench}")
    named = starters + substitutes
    for player_id in sorted({pid for pid in named if named.count(pid) > 1}):
        blockers.append(f"duplicate_player:{player_id}")
    if captain_id is not None and captain_id not in starters:
        blockers.append(f"captain_not_starting:{captain_id}")
    if formation is not None and formation.strip():
        lines = formation_lines(formation)
        if sum(lines) + 1 != len(starters):
            blockers.append(
                f"formation_mismatch:{formation}={sum(lines) + 1}"
                f"!={len(starters)}")
    return SheetShape(starters, substitutes, captain_id,
                      formation.strip() if formation else None,
                      tuple(blockers))


@_sheet_dc(frozen=True, slots=True)
class PlayerKickoffFacts:
    player_id: int
    player_status: str  # active / inactive / suspended / retired / archived
    registration_status: str | None  # approved / pending / None when absent
    eligible_from: str | None  # ISO date the registration takes effect
    eligible_until: str | None  # ISO date it lapses, inclusive
    suspended_on: bool  # active suspension covering the fixture date
    clearance_valid: bool  # medical clearance covering the fixture date


@_sheet_dc(slots=True, frozen=True)
class LineupVerdict(_BlockerVerdict):
    fixture_on: str
    eligible_ids: tuple[int, ...]
    blockers: tuple[tuple[int, str], ...]  # (player_id, stable code)

    def codes_for(self, player_id: int) -> tuple[str, ...]:
        return tuple(code for pid, code in self.blockers if pid == player_id)


def lineup_eligibility(facts: tuple[PlayerKickoffFacts, ...],
                       fixture_on: str) -> LineupVerdict:
    """Kickoff eligibility for every named player, blockers accumulated.

    A player may play when the player record is active, an approved
    registration covers the fixture date inside its eligibility
    window, no suspension covers that date, and a medical clearance
    does.  Each failure is its own stable code so a sheet can be
    corrected player by player; dates compare as ISO strings, which
    order chronologically, and window ends are inclusive.
    """
    _sheet_refuse(len(fixture_on) != 10 or fixture_on[4] != "-",
                  "sheet_fixture_date_invalid",
                  f"fixture date {fixture_on!r} is not an ISO date")
    eligible: list[int] = []
    blockers: list[tuple[int, str]] = []
    for fact in facts:
        codes: list[str] = []
        if fact.player_status != "active":
            codes.append(f"player_not_active:{fact.player_status}")
        if fact.registration_status != "approved":
            codes.append(
                f"registration_not_approved:{fact.registration_status}")
        if fact.eligible_from is not None and fixture_on < fact.eligible_from:
            codes.append(f"eligibility_not_started:{fact.eligible_from}")
        if fact.eligible_until is not None and fixture_on > fact.eligible_until:
            codes.append(f"eligibility_lapsed:{fact.eligible_until}")
        if fact.suspended_on:
            codes.append("suspended_on_fixture_date")
        if not fact.clearance_valid:
            codes.append("clearance_not_valid")
        if codes:
            blockers.extend((fact.player_id, code) for code in codes)
        else:
            eligible.append(fact.player_id)
    return LineupVerdict(fixture_on, tuple(eligible), tuple(blockers))
