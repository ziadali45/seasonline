import pytest

from seasonline.errors import InputError
from seasonline.money import allocate_cents, format_cents, parse_cents, percent_cents, split_cents


@pytest.mark.parametrize(
    ("text", "cents"),
    [("12", 1200), ("12.3", 1230), ("12.34", 1234), ("-5.00", -500), ("0.01", 1), (" 7.50 ", 750)],
)
def test_parse_cents_exact(text: str, cents: int) -> None:
    assert parse_cents(text) == cents


@pytest.mark.parametrize("text", ["12.345", "1,000.00", "$12.00", "", "abc", "1_000", "NaN", "inf"])
def test_parse_cents_refuses(text: str) -> None:
    with pytest.raises(InputError) as caught:
        parse_cents(text)
    assert caught.value.exit_code == 2


def test_fractional_cent_code() -> None:
    with pytest.raises(InputError) as caught:
        parse_cents("0.001")
    assert caught.value.code == "amount_fractional_cents"


@pytest.mark.parametrize(
    ("cents", "text"), [(1234, "12.34"), (-500, "-5.00"), (1, "0.01"), (0, "0.00"), (-1, "-0.01")]
)
def test_format_cents(cents: int, text: str) -> None:
    assert format_cents(cents) == text
    assert parse_cents(text) == cents


def test_split_cents_exact_remainder() -> None:
    assert split_cents(1000, 3) == [334, 333, 333]
    assert split_cents(-1000, 3) == [-334, -333, -333]
    assert split_cents(99, 1) == [99]
    assert sum(split_cents(12345, 7)) == 12345


def test_split_cents_refuses_zero_parts() -> None:
    with pytest.raises(InputError):
        split_cents(100, 0)


def test_percent_cents_floors_toward_zero() -> None:
    assert percent_cents(10000, 250) == 250
    assert percent_cents(999, 333) == 33
    assert percent_cents(-999, 333) == -33
    with pytest.raises(InputError):
        percent_cents(100, -1)


def test_allocate_cents_largest_remainder() -> None:
    assert allocate_cents(1000, [1, 1, 1]) == [334, 333, 333]
    assert allocate_cents(100, [2, 3, 5]) == [20, 30, 50]
    assert allocate_cents(101, [1, 2]) == [34, 67]
    assert allocate_cents(-101, [1, 2]) == [-34, -67]
    assert allocate_cents(500, [0, 1]) == [0, 500]


@pytest.mark.parametrize("weights", [[], [0, 0], [1, -1]])
def test_allocate_cents_refuses(weights: list[int]) -> None:
    with pytest.raises(InputError):
        allocate_cents(100, weights)
