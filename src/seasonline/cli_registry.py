"""Verb registry: every CLI leaf declared once with its role gate.

Generic entity verbs derive from specs; domain verbs are declared in
the competition and operations tables and joined here.  The command
index, role-gate guard and bound-verb audit all read this registry, so
a verb cannot exist in the CLI but not the docs, or skip its role gate.
"""

from __future__ import annotations

from seasonline.cli_verb_types import A, Arg, D, S, Verb, req
from seasonline.cli_verbs_competition import COMPETITION_VERBS
from seasonline.cli_verbs_operations import OPERATIONS_VERBS
from seasonline.specs import all_entities

__all__ = ["ADMIN_VERBS", "DOMAIN_VERBS", "ROLES", "ROLE_RANK", "A", "Arg",
           "D", "Verb", "all_verbs", "generic_verbs", "req"]

ROLES = ("operator", "supervisor", "admin")
ROLE_RANK = {role: index for index, role in enumerate(ROLES)}

DOMAIN_VERBS: tuple[Verb, ...] = (*COMPETITION_VERBS, *OPERATIONS_VERBS)

ADMIN_VERBS: tuple[Verb, ...] = (
    D("init", "Create/migrate the database"),
    D("health", "Store health and entity counts"),
    D("metrics serve", "Serve /healthz and /metrics on localhost", args=(A("port", "int"),)),
    D("seed-demo", "Seed a small demonstrable league", role="supervisor",),
    S("export", "Export a JSON bundle", args=(req("path"),)),
    S("import", "Import a JSON bundle (per-row savepoints)",
         args=(req("path"),)),
    S("backup", "Verified database backup", args=(req("path"),)),
    D("restore", "Restore a verified backup over the database", role="admin", args=(req("path"),)),
    S("bundle validate", "Validate a bundle file without importing",
      args=(req("path"),)),
    S("bundle plan", "Plan a bundle import without writing",
      args=(req("path"),)),
    S("bundle manifest", "Manifest of a bundle file with digest",
      args=(req("path"),)),
    S("bundle page", "Page through exported rows of one entity",
      args=(req("entity"),
          A("limit", "int", default=50), A("offset", "int", default=0),
          A("status"), A("order_by", default="id"),
          A("descending", "bool"))),
    S("bundle dry-run", "Dry-run a bundle import, rolled back",
      args=(req("path"),)),
    D("backup-verify", "Verify a backup file read-only",
      role="supervisor", args=(req("path"),)),
    D("backup-restore-proof", "Prove what a restore would gain and lose",
      role="supervisor", args=(req("path"),)),
    D("audit trail", "Audit trail analytics over the stored log",
      args=(A("actor_name"),
          A("reversal_window_minutes", "int", default=1440),
          A("burst_threshold", "int", default=50),
          A("burst_window_minutes", "int", default=60),
          A("day_start", default="07:00"),
          A("day_end", default="19:00"))),
    D("audit segment", "Verify one audit chain segment",
      args=(req("from_id", "int"), req("to_id", "int"))),
    D("audit entity", "Audited history of one entity row",
      args=(req("entity"), req("entity_id", "int"))),
    D("integrity proof", "Proof behind integrity check verdicts", args=(A("check"),)),
    D("integrity repair-proof", "Preview derived-total repair writes",
      role="supervisor", args=(A("entity"),)),
    D("season export", "Export one season archive bundle",
      role="supervisor", args=(req("season_id", "int"), req("path"))),
    D("season verify-bundle", "Verify a season archive bundle",
      role="supervisor", args=(req("season_id", "int"), req("path"))),
    D("bundle compare", "Compare two bundle files row by row",
      role="supervisor", args=(req("left"), req("right"))),
    D("audit verify", "Verify the audit hash chain"),
    D("audit list", "Recent audit rows", args=(A("limit", "int", default=50), A("actor_name"))),
    D("commands", "List every command leaf"),
)


def generic_verbs() -> tuple[Verb, ...]:
    verbs: list[Verb] = []
    for verb_spec in all_entities():
        verbs.append(Verb(f"{verb_spec.name} add", f"Create a {verb_spec.name}"))
        verbs.append(Verb(f"{verb_spec.name} list", f"List {verb_spec.name} rows"))
        verbs.append(Verb(f"{verb_spec.name} show", f"Show one {verb_spec.name}"))
        verbs.append(Verb(f"{verb_spec.name} update", f"Update a {verb_spec.name}"))
        verbs.append(Verb(f"{verb_spec.name} transition",
                          f"Move a {verb_spec.name} through its lifecycle"))
    return tuple(verbs)


def all_verbs() -> tuple[Verb, ...]:
    return (*ADMIN_VERBS, *generic_verbs(), *DOMAIN_VERBS)

