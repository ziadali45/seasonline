"""Shared season-board return shape: one home for the header.

Every season board answers with the season it judged, the
explicit ``as_of`` it was read at, its own counts, and its
``lines`` last.  Spelling that header per adapter let boards
drift on key order and on whether ``as_of`` was echoed at all;
this is the one construction, so a board cannot forget either.
"""

from __future__ import annotations


def season_board(season_id: int, as_of: str | None = None,
                 lines: list[dict[str, object]] | None = None,
                 **counts: object) -> dict[str, object]:
    """Season board dict: header, then counts, then ``lines``.

    ``as_of`` is omitted only for boards read over a named span
    (``from_on``/``to_on`` ride in ``counts``); ``lines`` is
    omitted only for summary boards with no row detail.  Count
    order is the caller's declaration order, preserved exactly.
    """
    board: dict[str, object] = {"season_id": season_id}
    if as_of is not None:
        board["as_of"] = as_of
    board.update(counts)
    if lines is not None:
        board["lines"] = lines
    return board


def team_board(team_id: int, team: object, season_id: int | None = None,
               as_of: str | None = None, **counts: object) -> dict[str, object]:
    """Team board dict: team header, then season/as_of, then counts.

    Team-scoped boards opened with the same team/season/as_of
    header spelled per adapter; this keeps the key order one
    construction, omitting season or as_of only when the board
    is not read in that scope.
    """
    board: dict[str, object] = {"team_id": team_id, "team": team}
    if season_id is not None:
        board["season_id"] = season_id
    if as_of is not None:
        board["as_of"] = as_of
    board.update(counts)
    return board


def division_board(division_id: int, division: object,
                   as_of: str | None = None, **counts: object) -> dict[str, object]:
    """Division board dict: division header, then as_of, then counts."""
    board: dict[str, object] = {"division_id": division_id, "division": division}
    if as_of is not None:
        board["as_of"] = as_of
    board.update(counts)
    return board


def board_lines(rows: object, *fields: tuple[str, object]) -> list[dict[str, object]]:
    """Board line dicts from engine rows by declared field mapping.

    Each field is ``(key, attribute)`` or ``(key, callable)`` for
    the few values a board transforms (dates, flag lists); the
    mapping is the board's declaration, so a renamed engine
    field fails here instead of emitting a stale key.
    """
    if not isinstance(rows, (list, tuple)):
        return []
    lines: list[dict[str, object]] = []
    for row in rows:
        line: dict[str, object] = {}
        for key, source in fields:
            line[key] = source(row) if callable(source) else getattr(row, str(source))
        lines.append(line)
    return lines


def lower_median(values: list[int]) -> int | None:
    """Lower median of exact integer readings, None when empty.

    Gate forecasts, age profiles and reliability boards all read
    the lower median so one extreme reading cannot pull the
    centre; spelling it once keeps that choice identical.
    """
    if not values:
        return None
    ordered = sorted(values)
    return ordered[(len(ordered) - 1) // 2]


def verdict_count(rows: object, field: str, verdict: str) -> int:
    """Rows whose named verdict field equals ``verdict``.

    Boards count their own verdicts beside the lines; the field
    name is the engine's prefixed spelling, read once here so a
    renamed verdict cannot be counted under a stale attribute in
    one board and judged under the new one in another.
    """
    if not isinstance(rows, (list, tuple)):
        return 0
    return sum(1 for row in rows if getattr(row, field, None) == verdict)
