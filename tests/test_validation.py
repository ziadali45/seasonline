import pytest

from seasonline.errors import InputError
from seasonline.specs import F, choice, entity, req
from seasonline.validation import coerce_value, validate_payload, validate_status


def test_text_choice_and_blank_rules() -> None:
    name = req("name")
    assert coerce_value(name, "  Alpha  ") == "Alpha"
    with pytest.raises(InputError) as caught:
        coerce_value(name, "   ")
    assert caught.value.code == "field_required"
    sport = choice("sport", ("football", "hockey"), default="football")
    assert coerce_value(sport, "hockey") == "hockey"
    with pytest.raises(InputError) as caught:
        coerce_value(sport, "curling")
    assert caught.value.code == "field_choice"
    assert "football, hockey" in caught.value.message


def test_bool_spellings() -> None:
    flag = F("floodlights", "bool", default=False)
    for value in (True, "true", "YES", "1", "on"):
        assert coerce_value(flag, value) == 1
    for value in (False, "false", "No", "0", "off"):
        assert coerce_value(flag, value) == 0
    with pytest.raises(InputError) as caught:
        coerce_value(flag, "maybe")
    assert caught.value.code == "field_bool"


def test_int_and_range_rules() -> None:
    tier = F("tier", "int", default=1, minimum=1, maximum=10)
    assert coerce_value(tier, "3") == 3
    assert coerce_value(tier, 3) == 3
    with pytest.raises(InputError) as caught:
        coerce_value(tier, True)
    assert caught.value.code == "field_int"
    with pytest.raises(InputError) as caught:
        coerce_value(tier, "three")
    assert caught.value.code == "field_int"
    with pytest.raises(InputError) as caught:
        coerce_value(tier, 11)
    assert caught.value.code == "field_range"
    with pytest.raises(InputError):
        coerce_value(tier, 0)


def test_cents_exactness() -> None:
    amount = req("amount_cents", "cents", minimum=0)
    assert coerce_value(amount, "12.34") == 1234
    assert coerce_value(amount, 1234) == 1234
    with pytest.raises(InputError):
        coerce_value(amount, "12.345")  # fractional cent refused
    with pytest.raises(InputError) as caught:
        coerce_value(amount, 12.34)
    assert caught.value.code == "field_cents"
    with pytest.raises(InputError):
        coerce_value(amount, -1)


def test_date_and_time_normalised() -> None:
    day = req("starts_on", "date")
    assert coerce_value(day, "2026-09-05") == "2026-09-05"
    with pytest.raises(InputError):
        coerce_value(day, "2026-02-30")
    with pytest.raises(InputError):
        coerce_value(day, "05/09/2026")
    kickoff = req("kickoff_at", "time")
    assert coerce_value(kickoff, "15:00") == "15:00"
    with pytest.raises(InputError):
        coerce_value(kickoff, "25:00")


def test_payload_unknown_derived_required() -> None:
    league = entity("league")
    with pytest.raises(InputError) as caught:
        validate_payload(league, {"name": "X", "code": "X", "bogus": 1})
    assert caught.value.code == "unknown_field"
    team = entity("team")
    with pytest.raises(InputError) as caught:
        validate_payload(team, {"registered_players": 5}, partial=True)
    assert caught.value.code == "derived_field"
    with pytest.raises(InputError) as caught:
        validate_payload(league, {"name": "Only Name"})
    assert caught.value.code == "field_required"
    cleaned = validate_payload(
        league, {"name": "City League", "code": "CL"}
    )
    assert cleaned["sport"] == "football"  # declared default applied
    partial = validate_payload(league, {"country": "Exampleland"}, partial=True)
    assert partial == {"country": "Exampleland"}


def test_validate_status() -> None:
    league = entity("league")
    assert validate_status(league, "active") == "active"
    with pytest.raises(InputError) as caught:
        validate_status(league, "banana")
    assert caught.value.code == "status_unknown"
