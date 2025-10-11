"""Photography consent for minors and declared usage scope.

Consent is scoped: a player may be photographed for the
match programme but not for sponsor advertising.  Declared
usage against consent scope is judged per player, and any
use beyond scope is named before publication, with minors
held to the stricter declared rule that sponsor use always
needs explicit scope.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty
from seasonline.errors import refuse_input_if as _photo_bad

__all__ = ("PhotoBoard", "PhotoLine", "PhotoUse", "photo_board")

PHOTO_SCOPES = ("none", "programme", "club_media", "sponsor")


class PhotoUse(NamedTuple):
    """One declared photographic use of a player."""

    photo_player: str
    photo_minor: bool
    photo_consent_scope: str
    photo_intended_use: str


class PhotoLine(NamedTuple):
    """Scope verdict for one intended use."""

    photo_line_player: str
    photo_line_intended_use: str
    photo_line_verdict: str


class PhotoBoard(NamedTuple):
    """All uses with beyond-scope count."""

    photo_lines: tuple[PhotoLine, ...]
    photo_beyond_scope: int
    photo_minors_beyond_scope: int


def photo_board(uses: Sequence[PhotoUse]) -> PhotoBoard:
    """Intended photographic use against consent scope."""
    refuse_empty(uses, "photo_no_uses", "no photographic uses declared")
    lines: list[PhotoLine] = []
    beyond = minors_beyond = 0
    for use in uses:
        _photo_bad(use.photo_consent_scope not in PHOTO_SCOPES
                   or use.photo_intended_use not in PHOTO_SCOPES,
                   "photo_scope_unknown",
                   f"scope for {use.photo_player!r} is not declared")
        _photo_bad(use.photo_intended_use == "none",
                   "photo_use_not_declared",
                   f"intended use for {use.photo_player!r} is none")
        within = (PHOTO_SCOPES.index(use.photo_intended_use)
                  <= PHOTO_SCOPES.index(use.photo_consent_scope))
        verdict = "within_scope" if within else "beyond_scope"
        if verdict == "beyond_scope":
            beyond += 1
            minors_beyond += use.photo_minor
        lines.append(PhotoLine(use.photo_player, use.photo_intended_use,
                               verdict))
    lines.sort(key=lambda line: (line.photo_line_verdict != "beyond_scope",
                                 line.photo_line_player))
    return PhotoBoard(tuple(lines), beyond, minors_beyond)
