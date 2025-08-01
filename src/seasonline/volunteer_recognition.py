"""Volunteer recognition milestones from declared service.

Milestones are declared service thresholds (seasons and
hours); a volunteer qualifies on both together, and the
board names who crosses a milestone this season so thanks
are given in the season they are earned.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("Milestone", "RecognitionBoard", "RecognitionLine",
           "VolunteerService", "recognition_board")


class Milestone(NamedTuple):
    """One declared recognition threshold."""

    milestone_name: str
    milestone_seasons: int
    milestone_hours: int


class VolunteerService(NamedTuple):
    """One volunteer's declared service to date."""

    service_name: str
    service_seasons: int
    service_hours: int
    service_hours_this_season: int


class RecognitionLine(NamedTuple):
    """Highest milestone earned and any crossed this season."""

    recognition_line_name: str
    recognition_line_milestone: str | None
    recognition_line_crossed: str | None


class RecognitionBoard(NamedTuple):
    """All volunteers with this season's crossings counted."""

    recognition_lines: tuple[RecognitionLine, ...]
    recognition_crossed: int


def _earned(service: VolunteerService, seasons: int, hours: int,
            milestones: Sequence[Milestone]) -> str | None:
    earned = [milestone.milestone_name for milestone in milestones
              if seasons >= milestone.milestone_seasons
              and hours >= milestone.milestone_hours]
    return earned[-1] if earned else None


def recognition_board(volunteers: Sequence[VolunteerService],
                      milestones: Sequence[Milestone]) -> RecognitionBoard:
    """Milestones earned, and crossed this season, per volunteer."""
    refuse_empty(volunteers, "recognition_no_volunteers",
                 "no volunteers supplied")
    refuse_empty(milestones, "recognition_no_milestones",
                 "no recognition milestones declared")
    ordered = sorted(milestones, key=lambda item: item.milestone_hours)
    lines: list[RecognitionLine] = []
    crossed = 0
    for volunteer in volunteers:
        refuse_negative("recognition_count_negative",
                        f"volunteer {volunteer.service_name!r}",
                        volunteer.service_seasons, volunteer.service_hours,
                        volunteer.service_hours_this_season)
        now = _earned(volunteer, volunteer.service_seasons,
                      volunteer.service_hours, ordered)
        before = _earned(volunteer, volunteer.service_seasons - 1,
                         volunteer.service_hours
                         - volunteer.service_hours_this_season, ordered)
        crossed_name = now if now != before else None
        crossed += crossed_name is not None
        lines.append(RecognitionLine(volunteer.service_name, now,
                                     crossed_name))
    lines.sort(key=lambda line: (line.recognition_line_crossed is None,
                                 line.recognition_line_name))
    return RecognitionBoard(tuple(lines), crossed)
