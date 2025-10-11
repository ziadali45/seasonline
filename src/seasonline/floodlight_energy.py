"""Floodlight energy and LED retrofit payback.

Floodlight load is declared per venue with hours of use;
the board prices season energy at a declared tariff and
judges an LED retrofit on simple payback in seasons, so a
venue can see whether efficiency or tariff is the binding
cost before committing capital.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("FloodlightBoard", "FloodlightLine", "FloodlightVenue",
           "floodlight_board")


class FloodlightVenue(NamedTuple):
    """Declared floodlight facts for one venue."""

    floodlight_venue: str
    floodlight_load_kw: int
    floodlight_hours: int
    floodlight_led_load_kw: int
    floodlight_retrofit_cost_cents: int


class FloodlightLine(NamedTuple):
    """Energy and payback verdict for one venue."""

    floodlight_line_venue: str
    floodlight_line_season_kwh: int
    floodlight_line_season_cost_cents: int
    floodlight_line_saving_cents: int
    floodlight_line_payback_seasons_bp: int
    floodlight_line_verdict: str


class FloodlightBoard(NamedTuple):
    """All venues with total season cost."""

    floodlight_lines: tuple[FloodlightLine, ...]
    floodlight_total_cost_cents: int
    floodlight_worth_retrofit: int


def floodlight_board(venues: Sequence[FloodlightVenue], *,
                     tariff_cents_per_kwh: int,
                     max_payback_seasons: int = 5) -> FloodlightBoard:
    """Floodlight season cost and retrofit payback."""
    refuse_empty(venues, "floodlight_no_venues", "no venues declared")
    refuse_negative("floodlight_tariff_negative", "tariff",
                    tariff_cents_per_kwh)
    lines: list[FloodlightLine] = []
    total_cost = worth = 0
    for venue in venues:
        refuse_negative("floodlight_count_negative",
                        f"venue {venue.floodlight_venue!r}",
                        venue.floodlight_load_kw, venue.floodlight_hours,
                        venue.floodlight_led_load_kw,
                        venue.floodlight_retrofit_cost_cents)
        season_kwh = venue.floodlight_load_kw * venue.floodlight_hours
        season_cost = season_kwh * tariff_cents_per_kwh
        saving = ((venue.floodlight_load_kw - venue.floodlight_led_load_kw)
                  * venue.floodlight_hours * tariff_cents_per_kwh)
        payback_bp = (venue.floodlight_retrofit_cost_cents * 10000
                      // saving if saving > 0 else 0)
        verdict = ("no_saving" if saving <= 0
                   else "retrofit_pays"
                   if payback_bp <= max_payback_seasons * 10000
                   else "retrofit_slow")
        worth += verdict == "retrofit_pays"
        total_cost += season_cost
        lines.append(FloodlightLine(venue.floodlight_venue, season_kwh,
                                    season_cost, saving, payback_bp,
                                    verdict))
    lines.sort(key=lambda line: -line.floodlight_line_season_cost_cents)
    return FloodlightBoard(tuple(lines), total_cost, worth)
