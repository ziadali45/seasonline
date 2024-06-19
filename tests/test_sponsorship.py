"""Sponsorship packages: rate card, pro-rating, exclusivity, invoicing."""

import random

from seasonline.errors import InputError
from seasonline.sponsorship import package_quote
from tests.factories import assert_refusals

SEASON = {"season_starts_on": "2026-08-01", "season_ends_on": "2027-05-31"}


def _quote(tier: str = "official", rights: tuple = ("board", "programme"),
           starts_on: str = "2026-08-01", ends_on: str = "2027-05-31"):
    return package_quote(tier, rights, starts_on=starts_on,
                         ends_on=ends_on, **SEASON)


def test_package_quote_full_season_rate_card() -> None:
    full = _quote()
    assert full.quote_season_cents == 850_000
    assert full.quote_prorated_cents == 850_000
    assert full.quote_share_bp == 10_000
    assert (full.quote_covered_days, full.quote_season_days) == (304, 304)
    title = _quote(tier="title", rights=("naming",))
    assert title.quote_season_cents == 3_750_000
    supplier = _quote(tier="supplier", rights=("programme",))
    assert supplier.quote_season_cents == 125_000


def test_package_quote_midseason_prorating_floors() -> None:
    half = _quote(starts_on="2026-12-31")
    assert half.quote_covered_days == 152
    assert half.quote_prorated_cents == 425_000
    assert half.quote_share_bp == 5000
    one_day = _quote(starts_on="2027-05-31")
    assert one_day.quote_prorated_cents == 850_000 // 304
    assert one_day.quote_share_bp == 32


def test_package_quote_refusals() -> None:
    quote_cases = (
        ("sponsor_tier", lambda: _quote(tier="headline")),
        ("sponsor_rights_empty", lambda: _quote(rights=())),
        ("sponsor_right_unknown", lambda: _quote(rights=("tattoo",))),
        ("sponsor_right_duplicate", lambda: _quote(rights=("board", "board"))),
        ("sponsor_season_span", lambda: package_quote(
            "official", ("board",), season_starts_on="2027-01-01",
            season_ends_on="2026-01-01", starts_on="2026-08-01",
            ends_on="2027-05-31")),
        ("sponsor_cover_span",
         lambda: _quote(starts_on="2027-01-01", ends_on="2026-12-01")),
        ("sponsor_cover_outside_season",
         lambda: _quote(starts_on="2026-07-01")),
        ("sponsor_cover_outside_season", lambda: _quote(ends_on="2027-06-01")),
    )
    assert_refusals(quote_cases, InputError)


def test_package_quote_property_prorated_never_exceeds_season() -> None:
    rng = random.Random(260504)
    for quote_trial in range(60):
        start_month = rng.randint(8, 12)
        quoted = _quote(starts_on=f"2026-{start_month:02d}-01")
        assert 0 < quoted.quote_prorated_cents <= quoted.quote_season_cents
        assert quote_trial >= 0
