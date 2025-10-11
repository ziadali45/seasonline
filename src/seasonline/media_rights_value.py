"""Media rights value by declared audience delivery.

Rights fees often carry audience guarantees: delivered
audience against the guaranteed figure prices the make-good
owed, in cents, at the declared rate per thousand viewers.
Shortfall is stated, never netted against over-delivery
elsewhere.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("MediaBoard", "MediaLine", "MediaPackage", "media_board")


class MediaPackage(NamedTuple):
    """One media package: guarantee, delivery, rate."""

    media_name: str
    media_guaranteed_viewers: int
    media_delivered_viewers: int
    media_rate_cents_per_thousand: int


class MediaLine(NamedTuple):
    """Delivery verdict and make-good for one package."""

    media_line_name: str
    media_line_shortfall_viewers: int
    media_line_make_good_cents: int
    media_line_verdict: str


class MediaBoard(NamedTuple):
    """All packages with total make-good owed."""

    media_lines: tuple[MediaLine, ...]
    media_make_good_cents: int
    media_packages_short: int


def media_board(packages: Sequence[MediaPackage]) -> MediaBoard:
    """Audience shortfall and make-good per package."""
    refuse_empty(packages, "media_no_packages",
                 "no media packages declared")
    lines: list[MediaLine] = []
    total_make_good = short = 0
    for package in packages:
        refuse_negative("media_count_negative",
                        f"package {package.media_name!r}",
                        package.media_guaranteed_viewers,
                        package.media_delivered_viewers,
                        package.media_rate_cents_per_thousand)
        shortfall = max(0, package.media_guaranteed_viewers
                        - package.media_delivered_viewers)
        make_good = (shortfall * package.media_rate_cents_per_thousand
                     // 1000)
        verdict = ("shortfall" if shortfall
                   else "over_delivered"
                   if package.media_delivered_viewers
                   > package.media_guaranteed_viewers
                   else "delivered")
        short += verdict == "shortfall"
        total_make_good += make_good
        lines.append(MediaLine(package.media_name, shortfall,
                               make_good, verdict))
    lines.sort(key=lambda line: -line.media_line_make_good_cents)
    return MediaBoard(tuple(lines), total_make_good, short)
