"""Pure planning checks for bundle import, before any savepoint opens.

Over plain row dicts: schema-version compatibility, aggregated field
validation, natural-key collisions, dependency ordering, sequential id
remapping with reference rewriting, partial-import classification and
retry set.  Planning inputs refuse typed; bad rows return as data.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import NamedTuple

from seasonline.errors import InputError

Row = Mapping[str, object]
Problems = tuple["RowProblem", ...]

class FieldSpec(NamedTuple):
    name: str
    kind: str
    required: bool = True
class Compatibility(NamedTuple):
    bundle_version: int
    versions_behind: int
    verdict: str
class RowProblem(NamedTuple):
    entity: str
    row_index: int
    field: str
    code: str
    message: str
class DuplicateKey(NamedTuple):
    key: tuple[object, ...]
    indices: tuple[int, ...]
    collides_existing: bool
class ImportClassification(NamedTuple):
    applied: tuple[tuple[str, int], ...]
    skipped: tuple[tuple[str, int, str], ...]
    failed: tuple[tuple[str, int, str], ...]
    complete: bool
    partial: bool


def _fail(condition: bool, code: str, message: str) -> None:
    if condition:
        raise InputError(code, message)
def _blank(value: object) -> bool:
    return not isinstance(value, str) or not value.strip()
def _int_at_least(value: object, minimum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum

def check_bundle_compatibility(bundle_version: object, *, current_version: int,
                               oldest_supported: int) -> Compatibility:
    _fail(not _int_at_least(current_version, 1) or not _int_at_least(oldest_supported, 1)
          or current_version < oldest_supported, "bundle_window_invalid",
          f"bad window {oldest_supported}..{current_version}")
    _fail(not _int_at_least(bundle_version, -2**31), "bundle_version_type",
          f"schema version not an integer: {bundle_version!r}")
    version = bundle_version if type(bundle_version) is int else 0
    _fail(version < 1, "bundle_version_nonpositive", f"schema {version} not positive")
    _fail(version > current_version, "bundle_version_future", f"{version}>{current_version}")
    _fail(version < oldest_supported, "bundle_version_too_old", f"{version}<{oldest_supported}")
    verdict = "current" if version == current_version else "older_supported"
    return Compatibility(version, current_version - version, verdict)

def _matches(kind: str, value: object) -> bool:
    if kind == "number":
        return (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value))
    return {"str": isinstance(value, str), "bool": type(value) is bool,
            "int": type(value) is int}[kind]

def validate_rows(entity: str, rows: Sequence[object], fields: Sequence[FieldSpec],
                  *, allow_unknown: bool = False) -> tuple[RowProblem, ...]:
    _fail(_blank(entity), "import_entity_blank", "entity name blank")
    _fail(not fields, "field_spec_empty", f"{entity} declares no fields")
    names = [spec.name for spec in fields]
    _fail(any(_blank(name) for name in names), "field_name_blank", f"{entity} blank field")
    _fail(len(set(names)) != len(names), "field_spec_duplicate", f"{entity}: {sorted(names)}")
    unknown = sorted({spec.kind for spec in fields} - {"str", "int", "bool", "number"})
    _fail(bool(unknown), "field_kind_unknown", f"{entity} kinds {unknown}")
    problems: list[RowProblem] = []
    for index, row in enumerate(rows):
        def add(field: str, code: str, message: str, at: int = index) -> None:
            problems.append(RowProblem(entity, at, field, code, message))
        if not isinstance(row, Mapping):
            add("", "row_not_object", f"{entity}[{index}] not an object")
        if isinstance(row, Mapping):
            for spec in fields:
                value = row.get(spec.name)
                if value is None and spec.required:
                    add(spec.name, "missing_required",
                        f"{entity}[{index}].{spec.name} required")
                if value is not None and not _matches(spec.kind, value):
                    add(spec.name, "wrong_type",
                        f"{entity}[{index}].{spec.name} not {spec.kind}")
                if value is not None and _matches(spec.kind, value) \
                        and spec.kind == "str" and _blank(value):
                    add(spec.name, "blank_value",
                        f"{entity}[{index}].{spec.name} blank")
            for key in (sorted(set(row) - set(names), key=repr)
                        if not allow_unknown else []):
                add(str(key), "unknown_field",
                    f"{entity}[{index}] undeclared {key!r}")
    return tuple(problems)

def validate_bundle(tables: Mapping[str, Sequence[object]],
                    specs: Mapping[str, Sequence[FieldSpec]],
                    *, allow_unknown: bool = False) -> Problems:
    return tuple(p for entity in sorted(tables) for p in
        (validate_rows(entity, tables[entity], specs[entity], allow_unknown=allow_unknown)
         if entity in specs else (RowProblem(entity, -1, "", "unknown_entity", entity),)))

def duplicate_natural_keys(entity: str, rows: Sequence[Row], key_fields: Sequence[str],
                           existing: Iterable[tuple[object, ...]] = (),
                           ) -> tuple[DuplicateKey, ...]:
    _fail(_blank(entity), "natural_key_entity_blank", "entity name blank")
    _fail(not key_fields, "natural_key_fields_empty", f"{entity} key has no fields")
    _fail(any(_blank(f) for f in key_fields), "natural_key_field_blank", f"{entity} blank field")
    _fail(len(set(key_fields)) != len(key_fields), "natural_key_field_duplicate",
          f"{entity} key fields {list(key_fields)}")
    existing_tagged: set[tuple[tuple[str, object], ...]] = set()
    for key in existing:
        _fail(len(key) != len(key_fields), "natural_key_existing_arity", f"{entity} {key!r}")
        try:
            existing_tagged.add(tuple((type(p).__name__, p) for p in key))
        except TypeError:
            raise InputError("natural_key_existing_unhashable", f"{entity} {key!r}") from None
    groups: dict[tuple[tuple[str, object], ...], tuple[tuple[object, ...], list[int]]] = {}
    for index, row in enumerate(rows):
        key = tuple(row.get(field) for field in key_fields)
        _fail(any(part is None for part in key), "natural_key_missing", f"{entity}[{index}]")
        _fail(any(isinstance(p, str) and _blank(p) for p in key), "natural_key_blank", f"[{index}]")
        try:
            groups.setdefault(tuple((type(p).__name__, p) for p in key), (key, []))[1].append(index)
        except TypeError:
            raise InputError("natural_key_unhashable", f"{entity}[{index}] {key!r}") from None
    found = [DuplicateKey(key, tuple(indices), tagged in existing_tagged)
             for tagged, (key, indices) in groups.items()
             if len(indices) > 1 or tagged in existing_tagged]
    return tuple(sorted(found, key=lambda dup: (dup.indices[0], repr(dup.key))))

def dependency_order(dependencies: Mapping[str, Sequence[str]]) -> tuple[str, ...]:
    for entity, deps in dependencies.items():
        _fail(_blank(entity), "dependency_entity_blank", "blank entity in graph")
        _fail(any(_blank(dep) for dep in deps), "dependency_name_blank", f"{entity} blank dep")
        _fail(len(set(deps)) != len(deps), "dependency_duplicate", f"{entity} deps {list(deps)}")
        unknown = sorted(set(deps) - set(dependencies))
        _fail(bool(unknown), "dependency_unknown", f"{entity} depends on {unknown}")
    remaining: dict[str, set[str]] = {name: set(deps) for name, deps in dependencies.items()}
    order: list[str] = []
    while remaining:
        ready = [name for name, waiting in remaining.items() if not waiting]
        _fail(not ready, "dependency_cycle", f"cycle among {sorted(remaining)}")
        chosen = min(ready)
        order.append(chosen)
        remaining = {n: w - {chosen} for n, w in remaining.items() if n != chosen}
    return tuple(order)

def plan_id_remap(tables: Mapping[str, Sequence[Row]],
                  starts: Mapping[str, int] | None = None) -> dict[str, dict[int, int]]:
    start_at = dict(starts or {})
    unknown = sorted(set(start_at) - set(tables))
    _fail(bool(unknown), "remap_start_unknown", f"starts for absent entities {unknown}")
    for entity, start in sorted(start_at.items()):
        _fail(not _int_at_least(start, 1), "remap_start_invalid", f"{entity} start {start!r}")
    plan: dict[str, dict[int, int]] = {}
    for entity in sorted(tables):
        mapping: dict[int, int] = {}
        for index, row in enumerate(tables[entity]):
            _fail("id" not in row, "remap_id_missing", f"{entity}[{index}] has no id")
            old = row["id"]
            _fail(not _int_at_least(old, -2**31), "remap_id_type", f"{entity}[{index}].id {old!r}")
            old_id = old if type(old) is int else 0
            _fail(old_id < 1, "remap_id_nonpositive", f"{entity}[{index}].id {old_id}")
            _fail(old_id in mapping, "remap_id_duplicate", f"{entity} id {old_id} twice")
            mapping[old_id] = start_at.get(entity, 1) + len(mapping)
        plan[entity] = mapping
    return plan

def rewrite_references(row: Row, references: Mapping[str, str],
                       remap: Mapping[str, Mapping[int, int]],
                       *, on_missing: str = "refuse") -> dict[str, object]:
    _fail(on_missing not in ("refuse", "keep"), "reference_mode_unknown", f"mode {on_missing!r}")
    rewritten = dict(row)
    for field in sorted(references):
        target = references[field]
        _fail(_blank(target), "reference_entity_blank", f"reference {field} blank entity")
        value = rewritten.get(field)
        if value is not None:
            _fail(not _int_at_least(value, -2**31), "reference_type", f"{field} id {value!r}")
            old_id = value if type(value) is int else 0
            mapped = remap.get(target, {}).get(old_id)
            _fail(mapped is None and on_missing == "refuse", "reference_unmapped",
              f"{field}={old_id} not in {target}")
            if mapped is not None:
                rewritten[field] = mapped
    return rewritten

def classify_outcomes(entries: Sequence[Row]) -> ImportClassification:
    seen: set[tuple[str, int]] = set()
    applied: list[tuple[str, int]] = []
    skipped: list[tuple[str, int, str]] = []
    failed: list[tuple[str, int, str]] = []
    for entry in entries:
        entity, index, state = entry.get("entity"), entry.get("index"), entry.get("status")
        _fail(_blank(entity), "outcome_entity_invalid", f"entity {entity!r}")
        name = entity.strip() if isinstance(entity, str) else ""
        _fail(not _int_at_least(index, 0), "outcome_index_invalid", f"index {index!r}")
        at = index if type(index) is int else -1
        _fail(state not in ("applied", "skipped", "failed"), "outcome_state_unknown", f"{state!r}")
        _fail((name, at) in seen, "outcome_duplicate", f"{name}[{at}] twice")
        seen.add((name, at))
        note = entry.get("reason")
        _fail(note is not None and not isinstance(note, str), "outcome_reason_type", f"{note!r}")
        text = note.strip() if isinstance(note, str) else ""
        _fail(state == "applied" and bool(text), "outcome_reason_unexpected", f"{name}[{at}]")
        _fail(state != "applied" and not text, "outcome_reason_required", f"{name}[{at}]")
        if state == "applied":
            applied.append((name, at))
        if state != "applied":
            (skipped if state == "skipped" else failed).append((name, at, text))
    return ImportClassification(tuple(sorted(applied)), tuple(sorted(skipped)),
                                tuple(sorted(failed)), not skipped and not failed,
                                bool(applied) and bool(skipped or failed))

def retry_set(outcome: ImportClassification, *, include_skipped: bool = False,
              attempts: Mapping[tuple[str, int], int] | None = None,
              max_attempts: int | None = None) -> tuple[tuple[str, int], ...]:
    _fail(max_attempts is not None and not _int_at_least(max_attempts, 1),
          "retry_limit_invalid", f"max_attempts {max_attempts!r}")
    known = set(outcome.applied) | {(e, i) for e, i, _ in outcome.skipped + outcome.failed}
    done = dict(attempts or {})
    for key in sorted(done):
        _fail(key not in known, "retry_attempt_unknown", f"attempts for unknown row {key}")
        _fail(not _int_at_least(done[key], 0), "retry_attempt_invalid", f"{key}={done[key]!r}")
    candidates = [(e, i) for e, i, _ in outcome.failed]
    candidates += [(e, i) for e, i, _ in outcome.skipped] if include_skipped else []
    candidates = [k for k in candidates if max_attempts is None or done.get(k, 0) < max_attempts]
    return tuple(sorted(candidates))
