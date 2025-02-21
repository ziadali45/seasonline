"""Harmonisation engines: cross-competition clashes judged exactly."""

from datetime import date

from seasonline.harmonisation import DatedFixture, clash_lines
from tests.factories import assert_refusals

SEP5 = date(2026, 9, 5)
SEP6 = date(2026, 9, 6)


def _harm_fixture(fid: int, competition: str, on: date, home: str, away: str,
                  venue: str | None = None, officials: tuple[str, ...] = ()) -> DatedFixture:
    return DatedFixture(harm_fixture_id=fid, harm_competition=competition, harm_on=on,
                        harm_home_club=home, harm_away_club=away, harm_venue=venue,
                        harm_officials=officials)


def test_clash_board_names_club_venue_and_official_collisions() -> None:
    clash_fixtures = (
        _harm_fixture(1, "Premier", SEP5, "Alpha", "Beta", "Arena", ("Ref One",)),
        _harm_fixture(2, "Cup", SEP5, "Alpha", "Gamma", "Arena", ("Ref One",)),
        _harm_fixture(3, "Premier", SEP6, "Beta", "Gamma", "Arena", ("Ref One",)))
    clash_board = clash_lines(clash_fixtures)
    assert [(row.clash_kind, row.clash_resource) for row in clash_board] == [
        ("club", "Alpha"), ("venue", "Arena"), ("official", "Ref One")]
    assert all(row.clash_competitions == ("Cup", "Premier") for row in clash_board)
    assert all(row.clash_fixture_ids == (1, 2) for row in clash_board)
    assert all(row.clash_on == SEP5 and row.clash_verdict == "cross_competition"
               for row in clash_board)


def test_clash_board_ignores_same_competition_double_headers() -> None:
    league_only = (_harm_fixture(4, "Premier", SEP5, "Alpha", "Beta", "Arena"),
                   _harm_fixture(5, "Premier", SEP5, "Alpha", "Gamma", "Arena"))
    assert clash_lines(league_only) == ()
    spread_out = (_harm_fixture(6, "Premier", SEP5, "Alpha", "Beta"),
                  _harm_fixture(7, "Cup", SEP6, "Alpha", "Gamma"))
    assert clash_lines(spread_out) == ()


def test_clash_inputs_refuse_typed() -> None:
    assert_refusals((
        ("harm_fixtures_empty", lambda: clash_lines(())),
        ("harm_fixture_id", lambda: clash_lines((_harm_fixture(0, "Cup", SEP5, "A", "B"),))),
        ("harm_fixture_duplicate", lambda: clash_lines((
            _harm_fixture(8, "Cup", SEP5, "A", "B"), _harm_fixture(8, "Cup", SEP6, "A", "C")))),
        ("harm_competition_blank", lambda: clash_lines((_harm_fixture(9, " ", SEP5, "A", "B"),))),
        ("harm_club_blank", lambda: clash_lines((_harm_fixture(10, "Cup", SEP5, "", "B"),))),
        ("harm_club_self", lambda: clash_lines((_harm_fixture(11, "Cup", SEP5, "A", "A"),))),
        ("harm_venue_blank", lambda: clash_lines((
            _harm_fixture(12, "Cup", SEP5, "A", "B", venue=" "),))),
        ("harm_officials_bad", lambda: clash_lines((
            _harm_fixture(13, "Cup", SEP5, "A", "B", officials=("Ref", "Ref")),))),
    ))


def test_protected_window_and_buffer_breaches_are_distinct() -> None:
    from seasonline.harmonisation import ProtectedWindow, protected_verdict

    protected_fixtures = (
        _harm_fixture(21, "Premier", date(2026, 10, 9), "Alpha", "Beta"),
        _harm_fixture(22, "Cup", date(2026, 10, 12), "Alpha", "Gamma"),
        _harm_fixture(23, "Premier", date(2026, 10, 20), "Beta", "Gamma"),
        _harm_fixture(24, "Final", date(2026, 10, 11), "Alpha", "Beta"))
    protected_window = ProtectedWindow("international break", date(2026, 10, 10),
                                       date(2026, 10, 14))
    protected_judged = protected_verdict(protected_fixtures, protected_window,
                                         buffer_days=2, exempt_competitions=("Final",))
    assert protected_judged.ok is False and protected_judged.protected_checked == 4
    assert protected_judged.protected_exempt == 1
    assert [(line.breach_fixture_id, line.breach_zone)
            for line in protected_judged.protected_lines] == [(21, "buffer"), (22, "window")]
    assert protected_judged.blockers == ("protected_buffer:21", "protected_window:22")
    protected_clear = protected_verdict(protected_fixtures[2:3], protected_window)
    assert protected_clear.ok is True and protected_clear.protected_lines == ()


def test_protected_window_inputs_refuse_typed() -> None:
    from seasonline.harmonisation import ProtectedWindow, protected_verdict

    protected_one = (_harm_fixture(25, "Cup", SEP5, "A", "B"),)
    protected_span = ProtectedWindow("break", SEP6, SEP5)
    protected_named = ProtectedWindow("break", SEP5, SEP6)
    assert_refusals((
        ("harm_protected_label", lambda: protected_verdict(
            protected_one, ProtectedWindow(" ", SEP5, SEP6))),
        ("harm_protected_span", lambda: protected_verdict(protected_one, protected_span)),
        ("harm_protected_buffer", lambda: protected_verdict(
            protected_one, protected_named, buffer_days=61)),
        ("harm_protected_exempt", lambda: protected_verdict(
            protected_one, protected_named, exempt_competitions=("Cup", "Cup"))),
    ))
