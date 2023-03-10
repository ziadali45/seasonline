"""Output rendering: tables for humans, JSON for scripts.  Format only."""

from __future__ import annotations

import json
from typing import Any

from seasonline.money import format_cents


def render_value(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def render_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "(no rows)"
    columns = list(rows[0].keys())
    widths = {
        column: max(len(column), *(len(render_value(row.get(column))) for row in rows))
        for column in columns
    }
    header = "  ".join(column.ljust(widths[column]) for column in columns)
    lines = [header, "  ".join("-" * widths[column] for column in columns)]
    for row in rows:
        lines.append(
            "  ".join(render_value(row.get(column)).ljust(widths[column])
                      for column in columns)
        )
    return "\n".join(lines)


def render_result(result: object, *, as_json: bool) -> str:
    if as_json:
        return json.dumps(result, indent=2, sort_keys=True, default=str)
    if isinstance(result, list):
        if result and isinstance(result[0], dict):
            return render_rows(result)
        return "\n".join(render_value(item) for item in result) or "(empty)"
    if isinstance(result, dict):
        rows = [
            {"field": key, "value": _scalar(value)}
            for key, value in result.items()
            if not isinstance(value, (dict, list))
        ]
        nested = {key: value for key, value in result.items()
                  if isinstance(value, (dict, list))}
        parts = [render_rows(rows)] if rows else []
        for key, value in nested.items():
            parts.append(f"{key}:")
            parts.append(render_result(value, as_json=False))
        return "\n".join(parts) or "(empty)"
    return render_value(result)


def _scalar(value: object) -> object:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return value


def money_cell(cents: int) -> str:
    return format_cents(cents)
