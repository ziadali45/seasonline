"""Safeguarding lead cover across pathway fixtures.

Every youth fixture needs a named safeguarding lead present;
declared assignments are judged per fixture, and one lead
covering two simultaneous fixtures is named as the clash it
is rather than counted twice.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty

__all__ = ("CoverBoard", "CoverFixture", "cover_board")


class CoverFixture(NamedTuple):
    """One youth fixture and its declared safeguarding lead."""

    cover_fixture_id: int
    cover_label: str
    cover_on: date
    cover_lead: str | None


class CoverBoard(NamedTuple):
    """Cover verdicts: uncovered and double-booked fixtures."""

    cover_fixtures: int
    cover_uncovered: tuple[int, ...]
    cover_double_booked: tuple[str, ...]
    cover_leads_used: int
    cover_verdict: str


def cover_board(fixtures: Sequence[CoverFixture]) -> CoverBoard:
    """Named-lead cover per youth fixture, clashes named."""
    refuse_empty(fixtures, "cover_no_fixtures",
                 "no youth fixtures supplied")
    uncovered = tuple(fixture.cover_fixture_id for fixture in fixtures
                      if not fixture.cover_lead)
    by_lead_day: dict[tuple[str, date], int] = {}
    for fixture in fixtures:
        if fixture.cover_lead:
            key = (fixture.cover_lead, fixture.cover_on)
            by_lead_day[key] = by_lead_day.get(key, 0) + 1
    double_booked = tuple(sorted(
        f"{lead} on {day.isoformat()}"
        for (lead, day), count in by_lead_day.items() if count > 1))
    verdict = ("uncovered_fixtures" if uncovered
               else "lead_double_booked" if double_booked else "covered")
    return CoverBoard(len(fixtures), uncovered, double_booked,
                      len({fixture.cover_lead for fixture in fixtures
                           if fixture.cover_lead}), verdict)
