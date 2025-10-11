import pytest

from seasonline.errors import InputError
from seasonline.money import allocate_cents, format_cents, parse_cents, percent_cents, split_cents
from tests.factories import assert_refusals, refused


@pytest.mark.parametrize(("text", "cents"),
    [("12", 1200), ("12.3", 1230), ("12.34", 1234), ("-5.00", -500), ("0.01", 1), (" 7.50 ", 750)],
)
def test_parse_cents_exact(text: str, cents: int) -> None:
    assert parse_cents(text) == cents


def test_parse_cents_refuses() -> None:
    money_cases = [
        (code, lambda text=text: parse_cents(text)) for text, code in [
            ("12.345", "amount_fractional_cents"), ("1,000.00", "amount_format"),
            ("$12.00", "amount_format"), ("", "amount_blank"),
            ("abc", "amount_format"), ("1_000", "amount_format"),
            ("NaN", "amount_format"), ("inf", "amount_format")]]
    assert_refusals(money_cases, InputError)


def test_fractional_cent_code() -> None:
    with refused("amount_fractional_cents", InputError):
        parse_cents("0.001")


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
    with refused("split_parts", InputError):
        split_cents(100, 0)


def test_percent_cents_floors_toward_zero() -> None:
    assert percent_cents(10000, 250) == 250
    assert percent_cents(999, 333) == 33
    assert percent_cents(-999, 333) == -33
    with refused("percent_negative", InputError):
        percent_cents(100, -1)


def test_allocate_cents_largest_remainder() -> None:
    assert allocate_cents(1000, [1, 1, 1]) == [334, 333, 333]
    assert allocate_cents(100, [2, 3, 5]) == [20, 30, 50]
    assert allocate_cents(101, [1, 2]) == [34, 67]
    assert allocate_cents(-101, [1, 2]) == [-34, -67]
    assert allocate_cents(500, [0, 1]) == [0, 500]


@pytest.mark.parametrize("weights", [[], [0, 0], [1, -1]])
def test_allocate_cents_refuses(weights: list[int]) -> None:
    with refused("allocate_weights", InputError):
        allocate_cents(100, weights)


@pytest.mark.parametrize("text,cents", [
    ("0", 0), ("0.00", 0), ("7", 700), ("7.5", 750), ("7.05", 705),
    ("-12.34", -1234), ("+3.00", 300), (" 9.99 ", 999),
    ("1000000.00", 100000000),])
def test_parse_cents_exact_values(text: str, cents: int) -> None:
    assert parse_cents(text) == cents
    assert parse_cents(format_cents(cents)) == cents


def test_parse_cents_refuses_inexact_or_decorated() -> None:
    decorated_cases = [
        (code, lambda text=text: parse_cents(text)) for text, code in [
            ("", "amount_blank"), (" ", "amount_blank"),
            ("abc", "amount_format"), ("1,000.00", "amount_format"),
            ("$5.00", "amount_format"), ("5.005", "amount_fractional_cents"),
            ("5.", "amount_format"), (".5", "amount_format"),
            ("1e3", "amount_format"), ("NaN", "amount_format"),
            ("inf", "amount_format"), ("-inf", "amount_format"),
            ("5.00.1", "amount_format"), ("--5", "amount_format"),
            ("5 dollars", "amount_format")]]
    assert_refusals(decorated_cases, InputError)


def test_format_cents_signs_and_padding() -> None:
    assert format_cents(0) == "0.00"
    assert format_cents(5) == "0.05"
    assert format_cents(-5) == "-0.05"
    assert format_cents(123456) == "1234.56"
    assert format_cents(-123456) == "-1234.56"


def test_split_cents_always_sums_to_total() -> None:
    for total in (0, 1, 2, 100, 101, 10001, -10001):
        for parts in (1, 2, 3, 7, 12):
            shares = split_cents(total, parts)
            assert len(shares) == parts
            assert sum(shares) == total
            assert max(shares) - min(shares) <= 1


def test_per_hundred_bp_exact_and_zero_units() -> None:
    from seasonline.money import per_hundred_bp

    assert per_hundred_bp(24, 3) == 800
    assert per_hundred_bp(25, 3) == 833
    assert per_hundred_bp(10, 0) == 0
