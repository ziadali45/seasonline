"""Value coercion and validation against entity specs.

One home for turning operator input (strings from CLI flags, JSON values from
imports) into stored values.  Unknown fields are refused, derived fields are
refused, ranges and choices are checked, and dates/times must be real --
nothing is silently clamped, defaulted or skipped.
"""

from __future__ import annotations

from typing import Any

from seasonline.errors import InputError
from seasonline.money import parse_cents
from seasonline.specs import Entity, Field
from seasonline.timeutil import parse_date, parse_time

_TRUE = {"true", "yes", "1", "on"}
_FALSE = {"false", "no", "0", "off"}


def coerce_value(item: Field, value: object) -> object:
    """Coerce one input value to its stored form or refuse with a typed error."""
    if value is None:
        if item.required:
            raise InputError("field_required", f"{item.name} is required")
        return None
    if item.kind in ("text", "choice"):
        text = str(value).strip()
        if item.required and not text:
            raise InputError("field_required", f"{item.name} must not be blank")
        if item.kind == "choice" and text not in item.choices:
            allowed = ", ".join(item.choices)
            raise InputError("field_choice", f"{item.name} must be one of: {allowed}")
        return text or None
    if item.kind == "bool":
        if isinstance(value, bool):
            return 1 if value else 0
        text = str(value).strip().lower()
        if text in _TRUE or text in _FALSE:
            return int(text in _TRUE)
        raise InputError("field_bool", f"{item.name} must be true or false, got {value!r}")
    if item.kind == "cents":
        cents = parse_cents(str(value), field=item.name) if isinstance(value, str) else value
        if isinstance(cents, bool) or not isinstance(cents, int):
            raise InputError("field_cents", f"{item.name} must be integer cents")
        _check_range(item, cents)
        return cents
    if item.kind in ("int", "ref"):
        number = _coerce_int(item, value)
        _check_range(item, number)
        return number
    if item.kind == "date":
        return parse_date(str(value), field=item.name).isoformat()
    if item.kind == "time":
        return parse_time(str(value), field=item.name).strftime("%H:%M")
    raise InputError("field_kind", f"{item.name} has unknown kind {item.kind!r}")


def _coerce_int(item: Field, value: object) -> int:
    if isinstance(value, bool):
        raise InputError("field_int", f"{item.name} must be an integer")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    try:
        return int(text, 10)
    except ValueError:
        raise InputError("field_int", f"{item.name} must be an integer, got {value!r}") from None


def _check_range(item: Field, number: int) -> None:
    if item.minimum is not None and number < item.minimum:
        raise InputError("field_range", f"{item.name} must be at least {item.minimum}")
    if item.maximum is not None and number > item.maximum:
        raise InputError("field_range", f"{item.name} must be at most {item.maximum}")


def validate_payload(
    entity: Entity, payload: dict[str, Any], *, partial: bool = False
) -> dict[str, Any]:
    """Validate an add/update payload; returns stored-form values.

    ``partial=True`` (updates) skips required checks for absent fields but
    still refuses unknown or derived fields that are present.
    """
    fields = entity.field_map()
    unknown_fields = sorted(set(payload) - set(fields))
    if unknown_fields:
        raise InputError("unknown_field",
            f"{entity.name} has no field(s): {', '.join(unknown_fields)}",
        )
    derived = sorted(name for name in payload if fields[name].derived)
    if derived:
        raise InputError("derived_field",
            f"{entity.name} field(s) are derived and cannot be set: {', '.join(derived)}",
        )
    cleaned: dict[str, Any] = {}
    for item in entity.writable_fields():
        if item.name in payload:
            cleaned[item.name] = coerce_value(item, payload[item.name])
        elif not partial:
            if item.default is not None:
                cleaned[item.name] = coerce_value(item, item.default)
            elif item.required:
                raise InputError("field_required", f"{entity.name}.{item.name} is required")
            if item.default is None and not item.required:
                cleaned[item.name] = None
    return cleaned


def validate_status(entity: Entity, status: str) -> str:
    if status not in entity.statuses:
        allowed = ", ".join(entity.statuses)
        raise InputError("status_unknown", f"{entity.name} status must be one of: {allowed}")
    return status
