"""Club retail inventory: sell-through and dead stock.

Declared stock lines are judged on sell-through share and
weeks of cover at the declared sales rate; dead stock is
valued at cost so write-down decisions see exact cents.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("RetailBoard", "RetailLine", "RetailStock", "retail_board")


class RetailStock(NamedTuple):
    """One retail line: bought, sold, weekly rate, cost."""

    retail_item: str
    retail_bought: int
    retail_sold: int
    retail_weekly_sales: int
    retail_cost_cents: int


class RetailLine(NamedTuple):
    """Sell-through verdict for one retail line."""

    retail_line_item: str
    retail_line_sell_through_bp: int
    retail_line_weeks_cover_bp: int
    retail_line_dead_value_cents: int
    retail_line_verdict: str


class RetailBoard(NamedTuple):
    """All lines with dead-stock value total."""

    retail_lines: tuple[RetailLine, ...]
    retail_dead_value_cents: int


def retail_board(stock: Sequence[RetailStock], *,
                 max_weeks_cover: int = 26) -> RetailBoard:
    """Sell-through and weeks of cover per retail line."""
    refuse_empty(stock, "retail_no_stock", "no retail stock declared")
    lines: list[RetailLine] = []
    dead_value = 0
    for item in stock:
        refuse_negative("retail_count_negative",
                        f"item {item.retail_item!r}",
                        item.retail_bought, item.retail_sold,
                        item.retail_weekly_sales, item.retail_cost_cents)
        remaining = item.retail_bought - item.retail_sold
        weeks_cover_bp = (remaining * 10000 // item.retail_weekly_sales
                          if item.retail_weekly_sales else 0)
        verdict = ("oversold" if remaining < 0
                   else "dead_stock"
                   if remaining and not item.retail_weekly_sales
                   else "overstocked"
                   if weeks_cover_bp > max_weeks_cover * 10000
                   else "healthy")
        dead = (remaining * item.retail_cost_cents
                if verdict in ("dead_stock", "overstocked") else 0)
        dead_value += dead
        lines.append(RetailLine(
            item.retail_item,
            basis_points_of(item.retail_sold, item.retail_bought),
            weeks_cover_bp, dead, verdict))
    lines.sort(key=lambda line: -line.retail_line_dead_value_cents)
    return RetailBoard(tuple(lines), dead_value)
