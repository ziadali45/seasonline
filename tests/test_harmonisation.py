"""Harmonisation engines: cross-competition clashes judged exactly."""

from datetime import date

from seasonline.harmonisation import DatedFixture, clash_lines
from tests.factories import refusal_batch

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
    with refusal_batch("clash_inputs_refuse_typed") as case:
        case('harm_fixtures_empty', lambda: clash_lines(()))
        case("harm_fixture_id", lambda: clash_lines((_harm_fixture(0, "Cup", SEP5, "A", "B"),)))
        case("harm_fixture_duplicate", lambda: clash_lines((
            _harm_fixture(8, "Cup", SEP5, "A", "B"), _harm_fixture(8, "Cup", SEP6, "A", "C"))))
        case("harm_competition_blank",
             lambda: clash_lines((_harm_fixture(9, " ", SEP5, "A", "B"),)))
        case("harm_club_blank", lambda: clash_lines((_harm_fixture(10, "Cup", SEP5, "", "B"),)))
        case("harm_club_self", lambda: clash_lines((_harm_fixture(11, "Cup", SEP5, "A", "A"),)))
        case("harm_venue_blank", lambda: clash_lines((
            _harm_fixture(12, "Cup", SEP5, "A", "B", venue=" "),)))
        case("harm_officials_bad", lambda: clash_lines((
            _harm_fixture(13, "Cup", SEP5, "A", "B", officials=("Ref", "Ref")),)))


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
    with refusal_batch("protected_window_inputs_refuse_typed") as case:
        case('harm_protected_label',
             lambda: protected_verdict(
                 protected_one,
                 ProtectedWindow(' ', SEP5, SEP6),
             ))
        case("harm_protected_span", lambda: protected_verdict(protected_one, protected_span))
        case("harm_protected_buffer", lambda: protected_verdict(
            protected_one, protected_named, buffer_days=61))
        case("harm_protected_exempt", lambda: protected_verdict(
            protected_one, protected_named, exempt_competitions=("Cup", "Cup")))


def test_density_board_ranks_combined_load_exactly() -> None:
    from seasonline.harmonisation import density_lines

    density_fixtures = (
        _harm_fixture(31, "Premier", date(2026, 9, 5), "Alpha", "Beta"),
        _harm_fixture(32, "Cup", date(2026, 9, 8), "Gamma", "Alpha"),
        _harm_fixture(33, "Premier", date(2026, 9, 12), "Alpha", "Gamma"),
        _harm_fixture(34, "Premier", date(2026, 10, 3), "Beta", "Gamma"))
    density_board = density_lines(density_fixtures, window_days=14, max_in_window=2)
    density_alpha = density_board[0]
    assert density_alpha.density_club == "Alpha" and density_alpha.density_fixtures == 3
    assert density_alpha.density_competitions == ("Cup", "Premier")
    assert density_alpha.density_span_days == 8 and density_alpha.density_busiest_window == 3
    assert density_alpha.density_busiest_starts_on == date(2026, 9, 5)
    assert density_alpha.density_cross_share_basis_points == 3333
    assert density_alpha.density_verdict == "dense"
    density_beta = next(row for row in density_board if row.density_club == "Beta")
    assert density_beta.density_fixtures == 2 and density_beta.density_verdict == "clear"
    assert density_beta.density_cross_share_basis_points == 0


def test_density_bounds_refuse_typed() -> None:
    from seasonline.harmonisation import density_lines

    density_one = (_harm_fixture(35, "Cup", SEP5, "A", "B"),)
    with refusal_batch("density_bounds_refuse_typed") as case:
        case('harm_density_window', lambda: density_lines(density_one, window_days=0))
        case("harm_density_window", lambda: density_lines(density_one, window_days=93))
        case("harm_density_cap", lambda: density_lines(density_one, max_in_window=0))
        case("harm_density_cap", lambda: density_lines(density_one, max_in_window=32))
    density_single = density_lines(density_one, window_days=7, max_in_window=1)
    assert [row.density_verdict for row in density_single] == ["clear", "clear"]


def test_density_stretched_at_cap_across_competitions() -> None:
    from seasonline.harmonisation import density_lines

    stretched_fixtures = (
        _harm_fixture(71, "Premier", date(2026, 9, 5), "Alpha", "Beta"),
        _harm_fixture(72, "Cup", date(2026, 9, 9), "Gamma", "Alpha"))
    stretched_board = density_lines(stretched_fixtures, window_days=14, max_in_window=2)
    assert stretched_board[0].density_club == "Alpha"
    assert stretched_board[0].density_busiest_window == 2
    assert stretched_board[0].density_verdict == "stretched"
    assert stretched_board[0].density_cross_share_basis_points == 5000
