from seasonline.errors import InputError
from seasonline.specs import F, choice, entity, req
from seasonline.validation import coerce_value, validate_payload, validate_status
from tests.factories import refused


def test_text_choice_and_blank_rules() -> None:
    name = req("name")
    assert coerce_value(name, "  Alpha  ") == "Alpha"
    with refused("field_required", InputError):
        coerce_value(name, "   ")
    sport = choice("sport", ("football", "hockey"), default="football")
    assert coerce_value(sport, "hockey") == "hockey"
    with refused("field_choice", InputError, message="football, hockey"):
        coerce_value(sport, "curling")


def test_bool_spellings() -> None:
    flag = F("floodlights", "bool", default=False)
    for value in (True, "true", "YES", "1", "on"):
        assert coerce_value(flag, value) == 1
    for value in (False, "false", "No", "0", "off"):
        assert coerce_value(flag, value) == 0
    with refused("field_bool", InputError):
        coerce_value(flag, "maybe")


def test_int_and_range_rules() -> None:
    tier = F("tier", "int", default=1, minimum=1, maximum=10)
    assert coerce_value(tier, "3") == 3
    assert coerce_value(tier, 3) == 3
    with refused("field_int", InputError):
        coerce_value(tier, True)
    with refused("field_int", InputError):
        coerce_value(tier, "three")
    with refused("field_range", InputError):
        coerce_value(tier, 11)
    with refused("field_range", InputError):
        coerce_value(tier, 0)


def test_cents_exactness() -> None:
    amount = req("amount_cents", "cents", minimum=0)
    assert coerce_value(amount, "12.34") == 1234
    assert coerce_value(amount, 1234) == 1234
    with refused("amount_fractional_cents", InputError):
        coerce_value(amount, "12.345")  # fractional cent refused
    with refused("field_cents", InputError):
        coerce_value(amount, 12.34)
    with refused("field_range", InputError):
        coerce_value(amount, -1)


def test_date_and_time_normalised() -> None:
    day = req("starts_on", "date")
    assert coerce_value(day, "2026-09-05") == "2026-09-05"
    with refused("date_invalid", InputError):
        coerce_value(day, "2026-02-30")
    with refused("date_format", InputError):
        coerce_value(day, "05/09/2026")
    kickoff = req("kickoff_at", "time")
    assert coerce_value(kickoff, "15:00") == "15:00"
    with refused("time_invalid", InputError):
        coerce_value(kickoff, "25:00")


def test_payload_unknown_derived_required() -> None:
    league = entity("league")
    with refused("unknown_field", InputError):
        validate_payload(league, {"name": "X", "code": "X", "bogus": 1})
    team = entity("team")
    with refused("derived_field", InputError):
        validate_payload(team, {"registered_players": 5}, partial=True)
    with refused("field_required", InputError):
        validate_payload(league, {"name": "Only Name"})
    cleaned = validate_payload(
        league, {"name": "City League", "code": "CL"}
    )
    assert cleaned["sport"] == "football"  # declared default applied
    partial = validate_payload(league, {"country": "Exampleland"}, partial=True)
    assert partial == {"country": "Exampleland"}


def test_validate_status() -> None:
    league = entity("league")
    assert validate_status(league, "active") == "active"
    with refused("status_unknown", InputError):
        validate_status(league, "banana")
