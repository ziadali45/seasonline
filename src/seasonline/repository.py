"""Generic repository over spec entities.

Create/read/update/transition/list for every declared entity, with payload
validation, reference existence checks, lifecycle enforcement and an audit
row per mutation -- all inside one transaction boundary.  Domain modules use
these primitives plus their own rules; they never write raw INSERT/UPDATE
against spec tables, which is how audit bypasses start.
"""

from __future__ import annotations

import functools
import json
import sqlite3
from collections.abc import Callable, Sequence
from datetime import date
from typing import Any, ParamSpec, TypeVar

from seasonline.errors import InputError, RefusalError, require_reason, require_status
from seasonline.specs import Entity
from seasonline.specs import entity as lookup
from seasonline.sql_shapes import ClauseBuilder
from seasonline.store import Row, Store
from seasonline.timeutil import parse_date
from seasonline.validation import coerce_value, validate_payload, validate_status

_FILTER_OPS = {"eq": "=", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}
# Snapshot derived totals capped by a source column on the same row:
# an imported applied/unallocated/served value past its cap is
# injected money or served bans, never a legitimate snapshot.
_DERIVED_CAPS: dict[str, tuple[tuple[str, str], ...]] = {
    "credit-note": (("applied_cents", "amount_cents"),),
    "payment": (("allocated_cents", "amount_cents"),
                ("unallocated_cents", "amount_cents")),
    "suspension": (("matches_served", "matches_banned"),),
}

ATOMIC_ACTIONS: dict[str, str] = {}
_P = ParamSpec("_P")
_R = TypeVar("_R")


def atomic(action: str, *, reason: bool = False,
           as_of: bool = False) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    """Run a domain write inside one BEGIN IMMEDIATE transaction.

    The action name is the audit vocabulary for the verb; validation and
    reads inside the decorated function therefore happen under the write
    lock, so check-then-write cannot race another writer.  Nested atomic
    calls join the outer transaction (Store.transaction semantics).
    ``reason=True`` / ``as_of=True`` declare the entry guards every such
    verb shares -- a non-blank recorded reason, a real ISO as-of date --
    checked before the lock is taken so a refused call writes nothing
    and holds nothing.
    """
    def decorate(func: Callable[_P, _R]) -> Callable[_P, _R]:
        @functools.wraps(func)
        def wrapper(*args: _P.args, **kwargs: _P.kwargs) -> _R:
            repo = args[0]
            if not isinstance(repo, Repository):
                raise TypeError(f"atomic {action}: first argument must be Repository")
            if reason:
                value = kwargs.get("reason")
                require_reason(value if isinstance(value, str) else None)
            if as_of:
                value = kwargs.get("as_of")
                parse_date(value if isinstance(value, str) else "", field="as_of")
            with repo.store.transaction():
                return func(*args, **kwargs)
        ATOMIC_ACTIONS[action] = func.__qualname__
        return wrapper
    return decorate


class Repository:
    def __init__(self, store: Store) -> None:
        self.store = store

    # -- reads ----------------------------------------------------------
    def get(self, entity_name: str, row_id: int) -> Row:
        row = self.find(entity_name, row_id)
        if row is None:
            raise RefusalError("not_found", f"{entity_name} {row_id} does not exist")
        return row

    def season_at(self, season_id: int, as_of: str) -> tuple[Row, date]:
        """Season row read at an explicit ``as_of`` day, validated.

        Season boards all open by fetching the season and proving
        the reading date is a real day; one spelling keeps a board
        from judging a missing season or a malformed date.
        """
        return self.get("season", season_id), parse_date(as_of, field="as_of")

    def fixture_and_division(self, fixture_id: int) -> tuple[Row, Row]:
        """Fixture plus its division: the pair scheduling rules reason over."""
        fixture = self.get("fixture", fixture_id)
        return fixture, self.get("division", int(fixture["division_id"]))

    @staticmethod
    def fixture_team_ids(fixture: Row) -> tuple[int, int]:
        """(home, away) team ids of a fixture row, in that order."""
        return int(fixture["home_team_id"]), int(fixture["away_team_id"])

    def fixture_season(self, fixture_id: int) -> Row:
        """The season a fixture belongs to, via its division."""
        _fixture, division = self.fixture_and_division(fixture_id)
        return self.get("season", int(division["season_id"]))

    def division_and_season(self, division_id: int) -> tuple[Row, Row]:
        """Division plus its season: scoring, windows and age bands live
        on those two rows, so views fetch the pair in one spelling."""
        division = self.get("division", division_id)
        return division, self.get("season", int(division["season_id"]))

    def team_context(self, team_id: int) -> tuple[Row, Row, Row]:
        """Team, its division and that division's season, in that order."""
        team = self.get("team", team_id)
        division, season = self.division_and_season(int(team["division_id"]))
        return team, division, season

    def row_in_status(self, entity_name: str, row_id: int,
                      allowed: tuple[str, ...], code: str) -> Row:
        """Fetch a row and refuse unless its status allows the verb."""
        row = self.get(entity_name, row_id)
        require_status(row, allowed, code, entity_name)
        return row

    def fixture_in_status(self, fixture_id: int, allowed: tuple[str, ...], code: str) -> Row:
        """Fetch a fixture and refuse unless its status allows the verb."""
        fixture = self.get("fixture", fixture_id)
        require_status(fixture, allowed, code, "fixture")
        return fixture

    def require_optional(self, entity_name: str, row_id: int | None) -> None:
        """Refuse when an optional reference names a missing row.

        ``None`` means the caller cleared the reference, which is
        always allowed; a supplied id must exist, so a typo cannot
        silently detach a row from its team or venue.
        """
        if row_id is not None:
            self.get(entity_name, row_id)

    def find(self, entity_name: str, row_id: int) -> Row | None:
        table = lookup(entity_name).table
        return self.store.query_one(f'SELECT * FROM "{table}" WHERE id = ?', (row_id,))

    def get_many(self, entity_name: str, row_ids: Sequence[int]) -> dict[int, Row]:
        """Batch fetch by id in one query (json_each IN-list, no N+1)."""
        if not row_ids:
            return {}
        rows = self.store.query(f'SELECT * FROM "{lookup(entity_name).table}"'
            " WHERE id IN (SELECT value FROM json_each(?))", (json_ids(row_ids),),
        )
        return {int(row["id"]): row for row in rows}

    def list_rows(self,
        entity_name: str, *,
        status: str | None = None, filters: dict[str, Any] | None = None,
        order_by: str = "id", limit: int | None = None,) -> list[Row]:
        listed_spec = lookup(entity_name)
        listing = ClauseBuilder()
        if status is not None:
            validate_status(listed_spec, status)
        listing.add_if(status is not None, "status = ?", status)
        for name, value in (filters or {}).items():
            column, op = _filter_column(listed_spec, name)
            listing.add(f'"{column}" {_FILTER_OPS[op]} ?', value)
        order = _order_column(listed_spec, order_by)
        sql = f'SELECT * FROM "{listed_spec.table}"' + listing.where_sql
        sql += f' ORDER BY "{order}"'
        bound = listing.bound
        if limit is not None:
            if limit <= 0:
                raise InputError("limit_positive", "limit must be positive")
            sql += " LIMIT ?"
            bound = (*bound, limit)
        return self.store.query(sql, bound)

    def count(self, entity_name: str, *, status: str | None = None) -> int:
        counted_spec = lookup(entity_name)
        if status is not None:
            validate_status(counted_spec, status)
        clause = " WHERE status = ?" if status is not None else ""
        return self.store.scalar_int(f'SELECT COUNT(*) FROM "{counted_spec.table}"{clause}',
            (status,) if status is not None else ())

    # -- writes ---------------------------------------------------------
    def create(self, entity_name: str, payload: dict[str, Any], *, actor: str, at: str,
        status: str | None = None,) -> Row:
        created_spec = lookup(entity_name)
        cleaned = validate_payload(created_spec, payload)
        chosen = validate_status(created_spec, status or created_spec.initial_status)
        with self.store.transaction():
            self._check_refs(created_spec, cleaned)
            columns = ["status", "created_at", "updated_at", *cleaned]
            marks = ", ".join("?" for _ in columns)
            names = ", ".join(f'"{name}"' for name in columns)
            try:
                row_id = self.store.execute(
                    f'INSERT INTO "{created_spec.table}" ({names}) VALUES ({marks})',
                    (chosen, at, at, *cleaned.values()),)
            except sqlite3.IntegrityError as exc:
                raise _integrity_refusal(created_spec, exc) from None
            self.store.audit(actor=actor, action="create", entity=entity_name,
                             entity_id=row_id, detail={"status": chosen}, at=at)
            return self.get(entity_name, row_id)

    def update(self, entity_name: str, row_id: int, payload: dict[str, Any],
        *, actor: str, at: str,) -> Row:
        updated_spec = lookup(entity_name)
        cleaned = validate_payload(updated_spec, payload, partial=True)
        if not cleaned:
            raise InputError("update_empty", f"no fields to update on {entity_name}")
        with self.store.transaction():
            self.get(entity_name, row_id)  # re-read inside the write lock
            self._check_refs(updated_spec, cleaned)
            assignments = ", ".join(f'"{name}" = ?' for name in cleaned)
            try:
                self.store.execute(
                    f'UPDATE "{updated_spec.table}" SET {assignments}, updated_at = ? WHERE id = ?',
                    (*cleaned.values(), at, row_id),)
            except sqlite3.IntegrityError as exc:
                raise _integrity_refusal(updated_spec, exc) from None
            self.store.audit(actor=actor, action="update", entity=entity_name,
                             entity_id=row_id, detail={"fields": sorted(cleaned)}, at=at)
            return self.get(entity_name, row_id)

    def domain_transition(self, entity_name: str, row_id: int, to_status: str,
        actor: str, at: str, reason: str = "",) -> Row:
        """Domain-verb transition: the one spelling domain modules use."""
        return self.transition(entity_name, row_id, to_status,
            actor=actor, at=at, reason=reason, domain=True,)

    def transition_from(self, entity_name: str, row_id: int, allowed: tuple[str, ...],
        code: str, to_status: str, actor: str, at: str, reason: str = "") -> Row:
        """Guarded domain transition in one call.

        Refuses with the verb's own ``code`` unless the row currently sits
        in ``allowed``, then moves it to ``to_status`` -- the
        check-then-transition shape result, fixture and task verbs share,
        spelled once so the guard cannot be forgotten or reordered.
        """
        self.row_in_status(entity_name, row_id, allowed, code)
        return self.domain_transition(entity_name, row_id, to_status, actor, at, reason=reason)

    def transition(self, entity_name: str, row_id: int, to_status: str, *, actor: str, at: str,
        reason: str = "", domain: bool = False,) -> Row:
        """Move a row through its lifecycle; domain verbs pass ``domain=True``."""
        transition_spec = lookup(entity_name)
        validate_status(transition_spec, to_status)
        if transition_spec.domain_managed and not domain:
            raise RefusalError("domain_managed_transition",
                f"{entity_name} state is domain-managed; use its domain verbs",)
        with self.store.transaction():
            row = self.get(entity_name, row_id)
            current = str(row["status"])
            if to_status == current:
                raise RefusalError("transition_same", f"{entity_name} is already {to_status}")
            if to_status not in transition_spec.allowed_transitions(current):
                raise RefusalError("transition_invalid",
                    f"{entity_name} cannot move {current} -> {to_status}",)
            self.store.execute(
                f'UPDATE "{transition_spec.table}" SET status = ?, updated_at = ? WHERE id = ?',
                (to_status, at, row_id),)
            self.store.audit(actor=actor, action="transition", entity=entity_name, entity_id=row_id,
                             detail={"from": current, "to": to_status, "reason": reason}, at=at)
            return self.get(entity_name, row_id)

    def set_derived(
        self, entity_name: str, row_id: int, values: dict[str, Any], *, at: str) -> None:
        """Domain-only write of derived columns (no audit: derived, not a decision)."""
        derived_spec = lookup(entity_name)
        fields = {item.name: item for item in derived_spec.derived_fields()}
        bad = sorted(set(values) - set(fields))
        if bad:
            raise InputError("not_derived", f"{entity_name} non-derived field(s): {bad}")
        if not values:
            return
        # Derived values are stored-form integers, never operator text:
        # a bundle string "5" must not become 500 cents via money
        # parsing, None is only a fixture score, and an out-of-int64
        # value refuses typed instead of escaping as OverflowError.
        cleaned: dict[str, Any] = {}
        for name, value in values.items():
            if value is None and entity_name == "fixture":
                cleaned[name] = None
                continue
            if type(value) is not int or not -(2**63) <= value < 2**63:
                raise InputError("field_int", f"{name} must be integer stored form")
            cleaned[name] = coerce_value(fields[name], value)
        row = self.get(entity_name, row_id)
        merged = {**row, **cleaned}
        for derived_name, cap_name in _DERIVED_CAPS.get(entity_name, ()):
            if int(merged[derived_name] or 0) > int(merged[cap_name] or 0):
                raise InputError("field_range",
                    f"{derived_name} exceeds {cap_name}")
        assignments = ", ".join(f'"{name}" = ?' for name in cleaned)
        changed = self.store.update(
            f'UPDATE "{derived_spec.table}" SET {assignments}, updated_at = ? WHERE id = ?',
            (*cleaned.values(), at, row_id),)
        if changed != 1:
            raise RefusalError("not_found", f"{entity_name} {row_id} does not exist")

    # -- internals ------------------------------------------------------
    def _check_refs(self, spec: Entity, cleaned: dict[str, Any]) -> None:
        """Existence-check every ref field in one UNION ALL query.

        Table names come from the spec allowlist (``lookup``), values
        are bound; the first missing ref in field order refuses, as
        the per-field loop did.
        """
        checks = [(item, cleaned[item.name]) for item in spec.fields
                  if item.kind == "ref" and cleaned.get(item.name) is not None]
        if not checks:
            return
        branches = []
        params: list[Any] = []
        for index, (item, value) in enumerate(checks):
            branches.append(f'SELECT ? AS idx WHERE EXISTS'
                f' (SELECT 1 FROM "{lookup(item.ref).table}" WHERE id = ?)')
            params.extend((index, value))
        found = {int(row["idx"]) for row in self.store.query(
            " UNION ALL ".join(branches), tuple(params))}
        for index, (item, value) in enumerate(checks):
            if index not in found:
                raise RefusalError("reference_missing",
                    f"{spec.name}.{item.name} references missing "
                    f"{item.ref} {value}")


def json_ids(row_ids: Sequence[int]) -> str:
    """JSON array text for binding an id list into ``json_each(?)``.

    One home for the spelling: callers bind the result as a parameter
    instead of interpolating ids into SQL text.
    """
    return json.dumps([int(value) for value in row_ids])


def _filter_column(spec: Entity, name: str) -> tuple[str, str]:
    base, _, op = name.rpartition("__")
    if not base or op not in _FILTER_OPS:
        base, op = name, "eq"
    allowed = {"id", "status", *(item.name for item in spec.fields)}
    if base not in allowed:
        raise InputError("filter_unknown", f"{spec.name} cannot filter by {name!r}")
    return base, op


def _order_column(spec: Entity, order_by: str) -> str:
    allowed = {"id", "status", "created_at", "updated_at", *(item.name for item in spec.fields)}
    if order_by not in allowed:
        raise InputError("order_unknown", f"{spec.name} cannot order by {order_by!r}")
    return order_by


def _integrity_refusal(spec: Entity, exc: sqlite3.IntegrityError) -> RefusalError:
    message = str(exc)
    if "UNIQUE" in message:
        return RefusalError("unique_violation", f"{spec.name} already exists: {message}")
    if "FOREIGN KEY" in message:
        return RefusalError("reference_missing", f"{spec.name} reference missing: {message}")
    if "CHECK" in message:
        return RefusalError("check_violation", f"{spec.name} value refused: {message}")
    return RefusalError("integrity_violation", f"{spec.name}: {message}")

