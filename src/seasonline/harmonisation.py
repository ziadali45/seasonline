"""Inter-league and cup calendar harmonisation engines.

League, cup and playoff divisions share clubs, venues and
officials, so a date that is clear inside one competition can
still clash across the combined calendar.  These pure engines
judge dated fixtures from every division together: same-day
cross-competition clashes, protected windows no fixture may
enter, and how densely each club's combined calendar runs.
Malformed input is a typed refusal, never a repaired calendar.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass as _harm_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _harm_bad
from seasonline.money import basis_points_of
from seasonline.verdicts import BlockerVerdict


class DatedFixture(NamedTuple):
    """One fixture on the combined calendar, clubs already keyed."""

    harm_fixture_id: int
    harm_competition: str
    harm_on: date
    harm_home_club: str
    harm_away_club: str
    harm_venue: str | None = None
    harm_officials: tuple[str, ...] = ()
    harm_status: str = "scheduled"


class ClashLine(NamedTuple):
    """One resource double-booked across competitions on one day."""

    clash_kind: str
    clash_resource: str
    clash_on: date
    clash_competitions: tuple[str, ...]
    clash_fixture_ids: tuple[int, ...]
    clash_verdict: str


def checked_fixtures(fixtures: Sequence[DatedFixture]) -> tuple[DatedFixture, ...]:
    """Fixtures in date order, refusing blanks and duplicate ids.

    A club cannot play itself and an official cannot be named
    twice on one fixture; both shapes would fabricate clashes
    downstream, so they refuse here rather than being deduped.
    """
    _harm_bad(not fixtures, "harm_fixtures_empty", "at least one dated fixture is required")
    _harm_bad(any(row.harm_fixture_id < 1 for row in fixtures), "harm_fixture_id",
              "dated fixture id must be positive")
    _harm_bad(len({row.harm_fixture_id for row in fixtures}) != len(fixtures),
              "harm_fixture_duplicate", "dated fixture ids must be unique")
    _harm_bad(any(not row.harm_competition.strip() for row in fixtures),
              "harm_competition_blank", "dated fixture competition must be named")
    _harm_bad(any(not row.harm_home_club.strip() or not row.harm_away_club.strip()
                  for row in fixtures), "harm_club_blank", "dated fixture clubs must be named")
    _harm_bad(any(row.harm_home_club == row.harm_away_club for row in fixtures),
              "harm_club_self", "a club cannot play itself on the combined calendar")
    _harm_bad(any(row.harm_venue is not None and not row.harm_venue.strip()
                  for row in fixtures), "harm_venue_blank", "dated fixture venue must be named")
    _harm_bad(any(any(not name.strip() for name in row.harm_officials)
                  or len(set(row.harm_officials)) != len(row.harm_officials)
                  for row in fixtures), "harm_officials_bad",
              "dated fixture officials must be named once each")
    return tuple(sorted(fixtures, key=lambda row: (row.harm_on, row.harm_fixture_id)))


def _clash_resources(row: DatedFixture) -> tuple[tuple[str, str], ...]:
    """Every shared resource one fixture occupies on its date."""
    harm_resources = [("club", row.harm_home_club), ("club", row.harm_away_club)]
    if row.harm_venue is not None:
        harm_resources.append(("venue", row.harm_venue))
    harm_resources.extend(("official", name) for name in row.harm_officials)
    return tuple(harm_resources)


def clash_lines(fixtures: Sequence[DatedFixture]) -> tuple[ClashLine, ...]:
    """Same-day clashes where competitions collide over a resource.

    Only cross-competition collisions count: two league fixtures
    for one club on a day are that division's own scheduling
    fault, already judged there, while a league tie and a cup
    tie claiming the same club, venue or official is the
    harmonisation failure no single scheduler owns.  Rows sort
    club, venue, then official, earliest date first inside each.
    """
    clash_groups: dict[tuple[str, str, date], list[DatedFixture]] = {}
    for clash_row in checked_fixtures(fixtures):
        for clash_kind, clash_name in _clash_resources(clash_row):
            clash_groups.setdefault((clash_kind, clash_name, clash_row.harm_on),
                                    []).append(clash_row)
    clash_found: list[ClashLine] = []
    for (clash_kind, clash_name, clash_day), clash_rows in clash_groups.items():
        clash_competitions = tuple(sorted({row.harm_competition for row in clash_rows}))
        if len(clash_rows) > 1 and len(clash_competitions) > 1:
            clash_found.append(ClashLine(clash_kind=clash_kind, clash_resource=clash_name,
                clash_on=clash_day, clash_competitions=clash_competitions,
                clash_fixture_ids=tuple(sorted(row.harm_fixture_id for row in clash_rows)),
                clash_verdict="cross_competition"))
    clash_rank = {"club": 0, "venue": 1, "official": 2}
    return tuple(sorted(clash_found, key=lambda row: (clash_rank[row.clash_kind], row.clash_on,
                                                      row.clash_resource)))


class ProtectedWindow(NamedTuple):
    """A span no fixture may enter, named for the operator."""

    protected_label: str
    protected_starts_on: date
    protected_ends_on: date


class ProtectedLine(NamedTuple):
    """One fixture found inside a protected window or its buffer."""

    breach_fixture_id: int
    breach_competition: str
    breach_on: date
    breach_home_club: str
    breach_away_club: str
    breach_zone: str


@_harm_dataclass(frozen=True, slots=True, kw_only=True)
class ProtectedVerdict(BlockerVerdict):
    """Protected-window judgement: ok exactly when nothing intrudes."""

    protected_window_label: str
    protected_checked: int
    protected_exempt: int
    protected_lines: tuple[ProtectedLine, ...]


def protected_verdict(fixtures: Sequence[DatedFixture], window: ProtectedWindow, *,
                      buffer_days: int = 0,
                      exempt_competitions: tuple[str, ...] = ()) -> ProtectedVerdict:
    """Judge fixtures against a protected window and its buffer.

    Fixtures inside the window itself breach as ``window``;
    fixtures only inside the surrounding buffer breach as
    ``buffer``, so an international break can demand clear days
    either side without pretending they are the break.  Named
    exempt competitions (a cup final staged inside the window
    by agreement) are counted, never silently dropped.
    """
    _harm_bad(not window.protected_label.strip(), "harm_protected_label",
              "protected window must be named")
    _harm_bad(window.protected_ends_on < window.protected_starts_on, "harm_protected_span",
              "protected window ends before it starts")
    _harm_bad(not 0 <= buffer_days <= 60, "harm_protected_buffer",
              "protected buffer must lie in 0..60 days")
    _harm_bad(any(not name.strip() for name in exempt_competitions)
              or len(set(exempt_competitions)) != len(exempt_competitions),
              "harm_protected_exempt", "exempt competitions must be named once each")
    protected_ordered = checked_fixtures(fixtures)
    protected_lines: list[ProtectedLine] = []
    protected_exempt = 0
    for protected_row in protected_ordered:
        protected_gap = max((window.protected_starts_on - protected_row.harm_on).days,
                            (protected_row.harm_on - window.protected_ends_on).days, 0)
        if protected_gap <= buffer_days and protected_row.harm_competition in exempt_competitions:
            protected_exempt += 1
        elif protected_gap <= buffer_days:
            protected_zone = "window" if protected_gap == 0 else "buffer"
            protected_lines.append(ProtectedLine(breach_fixture_id=protected_row.harm_fixture_id,
                breach_competition=protected_row.harm_competition,
                breach_on=protected_row.harm_on, breach_home_club=protected_row.harm_home_club,
                breach_away_club=protected_row.harm_away_club, breach_zone=protected_zone))
    return ProtectedVerdict(protected_window_label=window.protected_label,
        protected_checked=len(protected_ordered), protected_exempt=protected_exempt,
        protected_lines=tuple(protected_lines),
        blockers=tuple(f"protected_{line.breach_zone}:{line.breach_fixture_id}"
                       for line in protected_lines))


class DensityLine(NamedTuple):
    """One club's combined-calendar density across competitions."""

    density_club: str
    density_fixtures: int
    density_competitions: tuple[str, ...]
    density_first_on: date
    density_last_on: date
    density_span_days: int
    density_busiest_window: int
    density_busiest_starts_on: date
    density_cross_share_basis_points: int
    density_verdict: str


def density_lines(fixtures: Sequence[DatedFixture], *, window_days: int = 14,
                  max_in_window: int = 4) -> tuple[DensityLine, ...]:
    """How densely each club's league-plus-cup calendar runs.

    The busiest rolling ``window_days`` span (inclusive) is the
    density that matters, not the season average a quiet month
    can hide; the cross-competition share counts fixtures
    outside the club's most frequent competition, the load no
    single scheduler controls.  A club is ``dense``
    above ``max_in_window`` fixtures in its busiest span,
    ``stretched`` exactly on it across two competitions, and
    ``clear`` otherwise.  Rows sort densest first, then club.
    """
    _harm_bad(not 1 <= window_days <= 92, "harm_density_window",
              "density window must lie in 1..92 days")
    _harm_bad(not 1 <= max_in_window <= 31, "harm_density_cap",
              "density window cap must lie in 1..31 fixtures")
    density_by_club: dict[str, list[DatedFixture]] = {}
    for density_row in checked_fixtures(fixtures):
        for density_club in (density_row.harm_home_club, density_row.harm_away_club):
            density_by_club.setdefault(density_club, []).append(density_row)
    density_found: list[DensityLine] = []
    for density_club, density_rows in density_by_club.items():
        density_days = [row.harm_on for row in density_rows]
        density_busiest = max(
            (sum(1 for day in density_days if 0 <= (day - start).days < window_days), start)
            for start in density_days)
        density_competitions = tuple(sorted({row.harm_competition for row in density_rows}))
        density_main = max(density_competitions, key=lambda name: sum(
            1 for row in density_rows if row.harm_competition == name))
        density_cross = sum(1 for row in density_rows if row.harm_competition != density_main)
        density_verdict = ("dense" if density_busiest[0] > max_in_window
                           else "stretched" if density_busiest[0] == max_in_window
                           and len(density_competitions) > 1 else "clear")
        density_found.append(DensityLine(density_club=density_club,
            density_fixtures=len(density_rows), density_competitions=density_competitions,
            density_first_on=density_days[0], density_last_on=density_days[-1],
            density_span_days=(density_days[-1] - density_days[0]).days + 1,
            density_busiest_window=density_busiest[0],
            density_busiest_starts_on=density_busiest[1],
            density_cross_share_basis_points=basis_points_of(density_cross, len(density_rows)),
            density_verdict=density_verdict))
    return tuple(sorted(density_found, key=lambda row: (-row.density_busiest_window,
                                                        -row.density_fixtures, row.density_club)))
