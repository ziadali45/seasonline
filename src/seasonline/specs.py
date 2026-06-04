"""Entity specifications: the one declaration every layer derives from.

An entity is declared once here (via the ``specs_*`` modules): its fields,
lifecycle, uniqueness and whether the domain manages its transitions.  DDL,
row validation, generic CLI verbs and the command index all derive from that
declaration, so a field cannot exist in the database but not the CLI, or in
the docs but not the code.

Derived fields (totals, balances, counts) are computed by domain code and are
excluded from generic add/update flags -- letting an operator type a derived
total is how ledgers stop reconciling.  Domain-managed entities refuse the
generic ``add``/``update``/``transition`` verbs; their rows change only
through domain verbs that enforce the surrounding rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field

KINDS = ("text", "int", "cents", "date", "time", "bool", "ref", "choice")


@dataclass(frozen=True)
class Field:
    name: str  # field name
    kind: str = "text"
    required: bool = False
    default: object = None
    choices: tuple[str, ...] = ()
    ref: str = ""  # entity name for kind == "ref"
    derived: bool = False
    minimum: int | None = None
    maximum: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"field {self.name}: unknown kind {self.kind!r}")
        if self.kind == "choice" and not self.choices:
            raise ValueError(f"field {self.name}: choice fields need choices")
        if self.kind == "ref" and not self.ref:
            raise ValueError(f"field {self.name}: ref fields need a target entity")


@dataclass(frozen=True)
class Entity:
    name: str  # entity name
    fields: tuple[Field, ...]
    statuses: tuple[str, ...] = ("active", "archived")
    transitions: dict[str, tuple[str, ...]] = field(default_factory=dict)
    domain_managed: bool = False
    generic_create: bool = False
    unique: tuple[tuple[str, ...], ...] = ()
    label_field: str = "name"

    @property
    def table(self) -> str:
        base = self.name.replace("-", "_")
        if base.endswith("y") and base[-2:-1] not in "aeiou":
            return base[:-1] + "ies"
        return base + "s"

    @property
    def initial_status(self) -> str:
        return self.statuses[0]

    def field_map(self) -> dict[str, Field]:
        return {item.name: item for item in self.fields}

    def writable_fields(self) -> tuple[Field, ...]:
        return tuple(item for item in self.fields if not item.derived)

    def derived_fields(self) -> tuple[Field, ...]:
        return tuple(item for item in self.fields if item.derived)

    def allowed_transitions(self, status: str) -> tuple[str, ...]:
        if self.transitions:
            return self.transitions.get(status, ())
        return tuple(item for item in self.statuses if item != status)


def F(name: str, kind: str = "text", *, required: bool = False,
      default: object = None, minimum: int | None = None, maximum: int | None = None) -> Field:
    """Terse field constructor keeping declaration tables readable."""
    return Field(name=name, kind=kind, required=required, default=default,
                 minimum=minimum, maximum=maximum)


def req(name: str, kind: str = "text", *, default: object = None,
        minimum: int | None = None, maximum: int | None = None) -> Field:
    return Field(name=name, kind=kind, required=True, default=default,
                 minimum=minimum, maximum=maximum)


def ref(name: str, target: str, *, required: bool = False, default: object = None) -> Field:
    return Field(name=name, kind="ref", ref=target, required=required, default=default)


def choice(name: str, choices: tuple[str, ...], *, required: bool = False,
           default: object = None) -> Field:
    return Field(name=name, kind="choice", choices=choices, required=required, default=default)


def derived(name: str, kind: str = "int", *, default: object = None,
            minimum: int | None = 0) -> Field:
    # Derived totals/counts/scores are non-negative unless a declaration
    # opts out (points after deductions, invoice balance after credit).
    return Field(name=name, kind=kind, derived=True, default=default, minimum=minimum)


# Season-scoped named entities (division, fee schedule, award) all
# open with the same two fields; one spelling keeps their identity
# shape identical when a fourth joins them.
SEASON_NAME = (ref("season_id", "season", required=True), req("name"))

_REGISTRY: dict[str, Entity] = {}


def register(entity: Entity) -> Entity:
    if entity.name in _REGISTRY:
        raise ValueError(f"duplicate entity declaration: {entity.name}")
    names = [item.name for item in entity.fields]
    if len(names) != len(set(names)):
        raise ValueError(f"{entity.name}: duplicate field names")
    for reserved in ("id", "status", "created_at", "updated_at"):
        if reserved in names:
            raise ValueError(f"{entity.name}: field {reserved!r} is reserved")
    if entity.label_field not in names:
        raise ValueError(f"{entity.name}: label field {entity.label_field!r} not declared")
    if entity.transitions:
        # A declared lifecycle must judge every status: a missing key
        # would silently read as terminal, a stray target as a status
        # no row can ever hold.
        missing = [status for status in entity.statuses
                   if status not in entity.transitions]
        stray = [target for targets in entity.transitions.values()
                 for target in targets if target not in entity.statuses]
        if missing or stray:
            raise ValueError(
                f"{entity.name}: transition map missing {missing} stray {stray}")
    _REGISTRY[entity.name] = entity
    return entity


def declare(name: str, fields: tuple[Field, ...], *,
    statuses: tuple[str, ...] = ("active", "archived"),
    transitions: dict[str, tuple[str, ...]] | None = None, domain_managed: bool = True,
    generic_create: bool = False,
    unique: tuple[tuple[str, ...], ...] = (), label_field: str = "name",) -> Entity:
    """Declare and register one entity; the specs_* tables use only this.

    Lifecycles are domain-managed by default: the generic transition verb
    refuses unless a declaration explicitly opts out with
    ``domain_managed=False`` for plain reference data (league, team, ...).
    ``generic_create=True`` is the narrow exception for draft rows with no
    domain create verb (communication, document); generic update and
    transition still refuse for every domain-managed entity.
    """
    return register(Entity(name=name, fields=fields, statuses=statuses,
        transitions=transitions or {}, domain_managed=domain_managed,
        generic_create=generic_create,
        unique=unique, label_field=label_field,))


def entity(name: str) -> Entity:
    if name not in _REGISTRY:
        all_entities()  # populate the registry from declaration modules
    try:
        return _REGISTRY[name]
    except KeyError:
        raise ValueError(f"unknown entity: {name}") from None


def all_entities() -> tuple[Entity, ...]:
    # Importing the declaration modules populates the registry exactly once.
    from seasonline import specs_competition, specs_finance, specs_operations, specs_people

    _ = (specs_competition, specs_finance, specs_operations, specs_people)
    return tuple(_REGISTRY[key] for key in sorted(_REGISTRY))


def dependency_order() -> tuple[Entity, ...]:
    """Entities parents-first by ref fields, for import and DDL creation.

    Alphabetical order (``all_entities``) is for display; inserting rows in
    that order would reference parents that do not exist yet.  Ties break
    alphabetically so the order is deterministic; a ref cycle is a
    declaration error and raises rather than importing in a wrong order.
    """
    entities = {item.name: item for item in all_entities()}
    unordered_entities = {name: {field.ref for field in item.fields
               if field.kind == "ref" and field.ref != name}
        for name, item in entities.items()}
    ordered: list[Entity] = []
    placed: set[str] = set()
    while unordered_entities:
        ready = sorted(name for name, deps in unordered_entities.items() if deps <= placed)
        if not ready:
            raise ValueError(f"entity ref cycle among: {', '.join(sorted(unordered_entities))}")
        for name in ready:
            ordered.append(entities[name])
            placed.add(name)
            del unordered_entities[name]
    return tuple(ordered)
