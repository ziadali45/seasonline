"""Matchday briefing completeness board."""

from seasonline.errors import InputError
from seasonline.matchday_briefing import briefing_board
from tests.factories import refused

TOPICS = ("safeguarding", "egress", "medical", "comms")


def test_briefing_missing_topics_named() -> None:
    board = briefing_board(required_topics=TOPICS,
                           covered_topics=("safeguarding", "comms"),
                           roster=20, attended=19)
    assert board.briefing_missing_topics == ("egress", "medical")
    assert board.briefing_topics_covered == 2
    assert board.briefing_attendance_bp == 9500
    assert board.briefing_verdict == "topics_missing"


def test_briefing_attendance_and_complete() -> None:
    low = briefing_board(required_topics=TOPICS, covered_topics=TOPICS,
                         roster=20, attended=12)
    assert low.briefing_verdict == "attendance_low"
    full = briefing_board(required_topics=TOPICS, covered_topics=TOPICS,
                          roster=20, attended=17)
    assert full.briefing_verdict == "complete"
    assert full.briefing_attendance_bp == 8500


def test_briefing_refusals() -> None:
    with refused("briefing_no_topics", InputError):
        briefing_board(required_topics=(), covered_topics=(), roster=1,
                       attended=1)
    with refused("briefing_count_negative", InputError):
        briefing_board(required_topics=TOPICS, covered_topics=TOPICS,
                       roster=-1, attended=0)
