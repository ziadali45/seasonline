"""Awards boards: ceremony readiness blockers."""

from seasonline.awards_boards import ReadinessFact, readiness_verdict
from seasonline.errors import InputError
from tests.factories import assert_refusals, refusal_batch


def test_readiness_verdict_ready_and_blocked() -> None:
    vote_ready = readiness_verdict(ReadinessFact("awards", ready_awarded=3, ready_ceremonies_held=1,
        ready_brackets_complete=1, ready_brackets_total=1))
    assert vote_ready.ready_verdict == "ready" and vote_ready.ready_blockers == ()
    assert vote_ready.ready_decided_basis_points == 10000
    vote_blocked = readiness_verdict(ReadinessFact(
        "active", ready_nominated=1, ready_shortlisted=2, ready_awarded=1,
        ready_citation_missing=1, ready_brackets_complete=1, ready_brackets_total=2))
    assert vote_blocked.ready_verdict == "blocked"
    assert vote_blocked.ready_blockers == ("season_phase:active", "shortlist_undecided:2",
        "citation_missing:1", "ceremonies_unheld:1-0")
    assert vote_blocked.ready_awards_total == 4
    assert vote_blocked.ready_decided_basis_points == 2500
    vote_empty = readiness_verdict(ReadinessFact("awards"))
    assert vote_empty.ready_blockers == ("no_awards",)


def test_readiness_verdict_refuses_malformed_counts() -> None:
    with refusal_batch("readiness_verdict_refuses_malformed_counts") as case:
        case('vote_readiness_phase', lambda: readiness_verdict(ReadinessFact(' ')))
        case("vote_readiness_counts", lambda: readiness_verdict(
            ReadinessFact("awards", ready_awarded=1, ready_citation_missing=2)))
        case('vote_readiness_counts',
             lambda: readiness_verdict(ReadinessFact('awards', ready_brackets_complete=2,
             ready_brackets_total=1)))


def test_honours_lines_flag_mismatch_and_missing_trophy() -> None:
    from seasonline.awards_boards import HonoursFact, honours_lines

    vote_board = honours_lines((
        HonoursFact("Premier Cup", 1, "Premier Cup Champions", "Alpha", "Alpha", "awarded", "held"),
        HonoursFact("Premier Cup", 2, "Premier Cup Runners-up", "Beta", "Gamma", None, "held"),
        HonoursFact("Premier Cup", 3, "Premier Cup Third place", "Delta", "Delta",
                    None, "scheduled"),
        HonoursFact("County Cup", 1, "County Cup Champions", "Alpha", None,
                    None, None),
    ))
    assert [(row.hon_bracket, row.hon_place) for row in vote_board] == [
        ("County Cup", 1), ("Premier Cup", 2), ("Premier Cup", 3),
        ("Premier Cup", 1)]
    assert vote_board[0].hon_flags == ("ceremony_missing",)
    assert vote_board[1].hon_flags == ("podium_mismatch", "trophy_not_awarded")
    assert vote_board[2].hon_verdict == "pending"
    assert vote_board[3].hon_verdict == "consistent"
    assert_refusals((("vote_honours_empty", lambda: honours_lines(())),
        ("vote_honours_place", lambda: honours_lines((
            HonoursFact("Cup", 4, "Cup Fourth", "Alpha", "Alpha", None, None),))),
        ("vote_honours_duplicate", lambda: honours_lines((
            HonoursFact("Cup", 1, "Cup Champions", "Alpha", "Alpha", None, None),
            HonoursFact("Cup", 1, "Cup Champions", "Alpha", "Alpha", None, None)))),), InputError)


def test_readiness_shares_and_complete_phase_nominations() -> None:
    vote_ready = readiness_verdict(ReadinessFact("awards", ready_awarded=3,
        ready_ceremonies_held=1, ready_brackets_complete=1, ready_brackets_total=1))
    assert vote_ready.ready_ceremony_bp == 10000
    assert vote_ready.ready_citation_bp == 10000
    assert vote_ready.ready_shortlist_bp == 0
    vote_blocked = readiness_verdict(ReadinessFact("active", ready_nominated=1,
        ready_shortlisted=2, ready_awarded=1, ready_citation_missing=1,
        ready_brackets_complete=1, ready_brackets_total=2))
    assert vote_blocked.ready_ceremony_bp == 0
    assert vote_blocked.ready_citation_bp == 0
    assert vote_blocked.ready_shortlist_bp == 5000
    vote_complete = readiness_verdict(ReadinessFact("complete", ready_nominated=2,
        ready_awarded=1, ready_ceremonies_held=1, ready_brackets_complete=1,
        ready_brackets_total=1))
    assert vote_complete.ready_blockers == ("nominations_undecided:2",)
    assert vote_complete.ready_verdict == "blocked"
    for vote_row in (vote_ready, vote_blocked, vote_complete):
        assert 0 <= vote_row.ready_ceremony_bp <= 10000
        assert 0 <= vote_row.ready_citation_bp <= 10000
        assert 0 <= vote_row.ready_shortlist_bp <= 10000


def test_honours_ceremony_without_podium_leg() -> None:
    from seasonline.awards_boards import HonoursFact, honours_lines

    vote_board = honours_lines((HonoursFact("County Cup", 1, "County Cup Champions", None, "Alpha",
                    "awarded", "held"),
        HonoursFact("County Cup", 2, "County Cup Runners-up", "Beta", "Beta", "awarded", "held"),
    ))
    assert vote_board[0].hon_place == 1
    assert vote_board[0].hon_flags == ("ceremony_without_podium",)
    assert vote_board[0].hon_verdict == "inconsistent"
    assert vote_board[1].hon_flags == ()
    assert vote_board[1].hon_verdict == "consistent"
