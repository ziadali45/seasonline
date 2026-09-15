"""Schema declaration: spec DDL, migration ledger and audit tables.

Split from ``store`` at the schema seam: this module declares what
the database looks like (column types, CREATE TABLE generation from
entity specs, the append-only migration ledger, audit/meta DDL),
while ``store`` owns the connection, transactions and the hash
chain.  ``store`` re-exports the names existing callers import.
"""

from __future__ import annotations

from seasonline.specs import Entity, Field

_SQL_TYPES = {
    "text": "TEXT",
    "choice": "TEXT",
    "date": "TEXT",
    "time": "TEXT",
    "int": "INTEGER",
    "cents": "INTEGER",
    "bool": "INTEGER",
    "ref": "INTEGER",
}

def _added_table(table: str, columns: str) -> str:
    """CREATE TABLE for a post-genesis entity: shared audit columns once."""
    return (f'CREATE TABLE IF NOT EXISTS "{table}" ('
            '"id" INTEGER PRIMARY KEY AUTOINCREMENT, '
            '"status" TEXT NOT NULL, "created_at" TEXT NOT NULL, '
            f'"updated_at" TEXT NOT NULL, {columns})')


# Append-only migration ledger.  Each entry is (version, description, sql).
# Version 1 creates every spec table; later versions only add, never rewrite.
MIGRATIONS: tuple[tuple[int, str, str], ...] = (
    (1, "spec tables and audit log", ""),  # DDL generated from specs below
    (2, "audit actor index", "CREATE INDEX IF NOT EXISTS audit_actor_idx ON audit_log(actor)"),
    (3, "fixture division date index",
     "CREATE INDEX IF NOT EXISTS fixtures_div_date_idx ON fixtures(division_id, scheduled_on)"),
    (4, "registration season index",
     "CREATE INDEX IF NOT EXISTS registrations_season_idx ON registrations(season_id, status)"),
    (5, "invoice team due index",
     "CREATE INDEX IF NOT EXISTS invoices_team_due_idx ON invoices(team_id, due_on)"),
    (6, "team sheet table", _added_table("team_sheets",
        '"fixture_id" INTEGER NOT NULL REFERENCES "fixtures"(id), '
        '"team_id" INTEGER NOT NULL REFERENCES "teams"(id), '
        '"submitted_on" TEXT NOT NULL, "formation" TEXT, '
        '"captain_player_id" INTEGER REFERENCES "players"(id), '
        '"starters" TEXT NOT NULL, "substitutes" TEXT, "notes" TEXT, '
        'UNIQUE ("fixture_id", "team_id")')),
    (7, "honours ceremony table", _added_table("honours_ceremonies",
        '"season_id" INTEGER NOT NULL REFERENCES "seasons"(id), '
        '"bracket_id" INTEGER NOT NULL REFERENCES "playoff_brackets"(id), '
        '"held_on" TEXT NOT NULL, '
        '"venue_id" INTEGER REFERENCES "venues"(id), '
        '"champion_team_id" INTEGER REFERENCES "teams"(id), '
        '"runner_up_team_id" INTEGER REFERENCES "teams"(id), '
        '"third_place_team_id" INTEGER REFERENCES "teams"(id), '
        '"notes" TEXT, UNIQUE ("bracket_id")')),
    (8, "write-off request table", _added_table("write_off_requests",
        '"invoice_id" INTEGER NOT NULL REFERENCES "invoices"(id), '
        '"amount_cents" INTEGER NOT NULL CHECK ("amount_cents" >= 1), '
        '"reason" TEXT NOT NULL, "requested_by" TEXT NOT NULL, '
        '"requested_on" TEXT NOT NULL, "decided_by" TEXT, '
        '"decided_on" TEXT, "decision_notes" TEXT, '
        '"credit_note_id" INTEGER REFERENCES "credit_notes"(id)')),
    (9, "invoice sponsor link",
     'ALTER TABLE "invoices" ADD COLUMN "sponsor_id"'
     ' INTEGER REFERENCES "sponsors"(id)'),
    (10, "discipline case decided date",
     'ALTER TABLE "discipline_cases" ADD COLUMN "decided_on" TEXT'),
)

GENESIS_HASH = "0" * 64


def _column_sql(entity: Entity, item: Field) -> str:
    sql_type = _SQL_TYPES[item.kind]
    parts = [f'"{item.name}"', sql_type]
    if item.required and not item.derived:
        parts.append("NOT NULL")
    if item.kind == "ref":
        from seasonline.specs import entity as lookup

        parts.append(f'REFERENCES "{lookup(item.ref).table}"(id)')
    if item.kind == "choice":
        allowed = ", ".join("'" + choice.replace("'", "''") + "'" for choice in item.choices)
        parts.append(f"CHECK (\"{item.name}\" IS NULL OR \"{item.name}\" IN ({allowed}))")
    if item.minimum is not None:
        parts.append(f'CHECK ("{item.name}" IS NULL OR "{item.name}" >= {item.minimum})')
    if item.maximum is not None:
        parts.append(f'CHECK ("{item.name}" IS NULL OR "{item.name}" <= {item.maximum})')
    return " ".join(parts)


def create_table_sql(entity: Entity) -> str:
    columns = [
        '"id" INTEGER PRIMARY KEY AUTOINCREMENT',
        '"status" TEXT NOT NULL',
        '"created_at" TEXT NOT NULL',
        '"updated_at" TEXT NOT NULL',
    ]
    columns.extend(_column_sql(entity, item) for item in entity.fields)
    for unique in entity.unique:
        cols = ", ".join(f'"{name}"' for name in unique)
        columns.append(f"UNIQUE ({cols})")
    body = ",\n    ".join(columns)
    return f'CREATE TABLE IF NOT EXISTS "{entity.table}" (\n    {body}\n)'


AUDIT_DDL = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    detail TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL
)
"""

META_DDL = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
)
"""
