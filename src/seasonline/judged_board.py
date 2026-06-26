"""One judging core behind the declared-facts planning boards.

Finals, history, finance, safeguarding and broadcast boards all
judge declared rows the same way: an exact basis-point rate, a
signed difference, a verdict against a floor (or against plan),
the binding row named, and an overall rate.  Spelling that loop
per board let verdict and binding choices drift; boards now
declare their rows, verdicts and floor, and this core judges.
Typed row, line, board and summary records stay with each board.
"""

import types
from collections.abc import Callable, Sequence
from typing import NamedTuple

from seasonline.errors import RefusalError, refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("DeclaredBoard", "JudgedBoard", "JudgedLine", "declare_board",
           "judge_board", "registered_boards", "run_board", "summary_verdict")


class JudgedLine(NamedTuple):
    """One judged row: declared, achieved, rate, difference, verdict."""

    judged_name: str
    judged_declared: int
    judged_achieved: int
    judged_rate_bp: int
    judged_diff: int
    judged_verdict: str


class JudgedBoard(NamedTuple):
    """Judged lines with the binding row and overall rate named."""

    judged_lines: tuple[JudgedLine, ...]
    judged_binding: str
    judged_overall_bp: int
    judged_total_diff: int


def judge_board(rows: Sequence[tuple[str, int, int]], *, floor_bp: int,
                verdicts: tuple[str, str, str], prefix: str,
                binding_by_rate: bool = False, against_plan: bool = False,
                end_to_end: bool = False) -> JudgedBoard:
    """Judge declared rows against a floor, or against plan.

    Floor boards verdict empty, below-floor, then at-or-above;
    plan boards verdict early, late, then on-plan, with the
    difference signed achieved-minus-declared.  Binding is the
    largest difference unless the board binds on fullest rate.
    Overall is pooled, unless the board reads end to end.
    """
    refuse_empty(rows, f"{prefix}_no_rows", f"no {prefix} rows declared")
    refuse_range(floor_bp, 0, 10000, f"{prefix}_floor_range",
                 f"{prefix} floor", " basis points")
    judged: list[JudgedLine] = []
    for name, declared, achieved in rows:
        refuse_negative(f"{prefix}_count_negative",
                        f"{prefix} row {name!r}", declared, achieved)
        rate = basis_points_of(achieved, declared)
        diff = achieved - declared if against_plan else declared - achieved
        if against_plan:
            verdict = (verdicts[0] if diff < 0
                       else verdicts[1] if diff > 0 else verdicts[2])
        else:
            verdict = (verdicts[0] if not declared
                       else verdicts[1] if rate < floor_bp else verdicts[2])
        judged.append(JudgedLine(name, declared, achieved, rate, diff,
                                 verdict))
    binding = max(judged, key=lambda line: line.judged_rate_bp
                  if binding_by_rate else line.judged_diff)
    overall = (basis_points_of(rows[-1][2], rows[0][1]) if end_to_end
               else basis_points_of(sum(row[2] for row in rows),
                                    sum(row[1] for row in rows)))
    return JudgedBoard(tuple(judged), binding.judged_name, overall,
                       sum(line.judged_diff for line in judged))


def summary_verdict(prefix: str, overall_bp: int, floor_bp: int) -> str:
    """Headline verdict: overall rate against the declared floor."""
    return (f"{prefix}_summary_strong" if overall_bp >= floor_bp
            else f"{prefix}_summary_watch")


class DeclaredBoard(NamedTuple):
    """Typed records and verbs one board declaration produces."""

    row: Callable[..., NamedTuple]
    line: Callable[..., NamedTuple]
    board: Callable[..., NamedTuple]
    summary: Callable[..., NamedTuple]
    board_fn: Callable[..., object]
    summary_fn: Callable[..., object]


def _record(name: str, fields: list[tuple[str, type]],
            module: str) -> Callable[..., NamedTuple]:
    """One prefixed record type; fields are the board's typed surface."""
    def populate(namespace: dict[str, object]) -> None:
        namespace["__annotations__"] = dict(fields)
        namespace["__module__"] = module

    record: Callable[..., NamedTuple] = types.new_class(
        name, (NamedTuple,), {}, populate)
    return record


def declare_board(prefix: str, stem: str, *, declared: str, achieved: str,
                  diff: str, verdicts: tuple[str, str, str], floor_bp: int,
                  module: str, binding_by_rate: bool = False,
                  against_plan: bool = False,
                  end_to_end: bool = False) -> DeclaredBoard:
    """Declare one judged board: records, judging verb, summary verb.

    The finals/finance/history/broadcast families differ only in
    prefix, field stems, verdict strings and floor; spelling the
    four records and two verbs per board was templated repetition
    the duplication ceiling conceded.  One declaration here keeps
    the typed surface (prefixed fields, refusal codes, summary
    verdicts) identical while the shape lives in one home.
    """
    row = _record(f"{stem}Row", [
        (f"{prefix}_row_name", str), (f"{prefix}_row_{declared}", int),
        (f"{prefix}_row_{achieved}", int)], module)
    line = _record(f"{stem}Line", [
        (f"{prefix}_line_name", str), (f"{prefix}_line_{declared}", int),
        (f"{prefix}_line_{achieved}", int), (f"{prefix}_line_rate_bp", int),
        (f"{prefix}_line_{diff}", int), (f"{prefix}_line_verdict", str)], module)
    board = _record(f"{stem}Board", [
        (f"{prefix}_lines", tuple), (f"{prefix}_binding", str),
        (f"{prefix}_overall_bp", int), (f"{prefix}_total_{diff}", int)], module)
    summary = _record(f"{stem}Summary", [
        (f"{prefix}_summary_verdict", str),
        (f"{prefix}_summary_binding", str),
        (f"{prefix}_summary_overall_bp", int)], module)
    def floor_from(kwargs: dict[str, int]) -> int:
        floor = kwargs.pop(f"{prefix}_floor_bp", floor_bp)
        if kwargs:
            raise TypeError(f"unexpected argument(s): {sorted(kwargs)}")
        return floor

    def board_fn(rows: Sequence[object], **kwargs: int) -> object:
        judged = judge_board(
            tuple((getattr(item, f"{prefix}_row_name"),
                   getattr(item, f"{prefix}_row_{declared}"),
                   getattr(item, f"{prefix}_row_{achieved}")) for item in rows),
            floor_bp=floor_from(kwargs), verdicts=verdicts, prefix=prefix,
            binding_by_rate=binding_by_rate, against_plan=against_plan,
            end_to_end=end_to_end)
        return board(tuple(line(*item) for item in judged.judged_lines),
                     judged.judged_binding, judged.judged_overall_bp,
                     judged.judged_total_diff)

    def summary_fn(board_value: object, **kwargs: int) -> object:
        overall = getattr(board_value, f"{prefix}_overall_bp")
        return summary(
            summary_verdict(prefix, overall, floor_from(kwargs)),
            getattr(board_value, f"{prefix}_binding"), overall)

    board_fn.__name__ = f"{prefix}_board"
    summary_fn.__name__ = f"{prefix}_summary"
    declared_board = DeclaredBoard(row, line, board, summary, board_fn, summary_fn)
    _REGISTRY[prefix] = declared_board
    return declared_board


# Every declaration registers itself here as its module is imported,
# so the board families are discoverable and runnable generically by
# prefix instead of only through their typed per-board verbs.
_REGISTRY: dict[str, DeclaredBoard] = {}


def registered_boards() -> tuple[str, ...]:
    """Prefixes of every board declared in imported modules, sorted."""
    return tuple(sorted(_REGISTRY))


def run_board(prefix: str, rows: Sequence[tuple[str, int, int]],
              *, floor_bp: int | None = None) -> object:
    """Judge plain (name, declared, achieved) rows on a named board."""
    declared_board = _REGISTRY.get(prefix)
    if declared_board is None:
        raise RefusalError("board_unknown", f"no board declared as {prefix!r}")
    row_type = declared_board.row
    typed_rows = [row_type(name, declared, achieved)
                  for name, declared, achieved in rows]
    kwargs = {} if floor_bp is None else {f"{prefix}_floor_bp": floor_bp}
    return declared_board.board_fn(typed_rows, **kwargs)
