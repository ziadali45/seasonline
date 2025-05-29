"""Awards boards: ceremony readiness blockers."""

from seasonline.awards_boards import ReadinessFact, readiness_verdict
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_readiness_verdict_ready_and_blocked() -> None:
    vote_ready = readiness_verdict(ReadinessFact(
        "awards", ready_awarded=3, ready_ceremonies_held=1,
        ready_brackets_complete=1, ready_brackets_total=1))
    assert vote_ready.ready_verdict == "ready" and vote_ready.ready_blockers == ()
    assert vote_ready.ready_decided_basis_points == 10000
    vote_blocked = readiness_verdict(ReadinessFact(
        "active", ready_nominated=1, ready_shortlisted=2, ready_awarded=1,
        ready_citation_missing=1, ready_brackets_complete=1,
        ready_brackets_total=2))
    assert vote_blocked.ready_verdict == "blocked"
    assert vote_blocked.ready_blockers == (
        "season_phase:active", "shortlist_undecided:2",
        "citation_missing:1", "ceremonies_unheld:1-0")
    assert vote_blocked.ready_awards_total == 4
    assert vote_blocked.ready_decided_basis_points == 2500
    vote_empty = readiness_verdict(ReadinessFact("awards"))
    assert vote_empty.ready_blockers == ("no_awards",)


def test_readiness_verdict_refuses_malformed_counts() -> None:
    assert_refusals((
        ("vote_readiness_phase", lambda: readiness_verdict(ReadinessFact(" "))),
        ("vote_readiness_counts", lambda: readiness_verdict(
            ReadinessFact("awards", ready_awarded=1, ready_citation_missing=2))),
        ("vote_readiness_counts", lambda: readiness_verdict(
            ReadinessFact("awards", ready_brackets_complete=2,
                          ready_brackets_total=1))),
    ), InputError)
