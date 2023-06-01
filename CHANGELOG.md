# Changelog

All notable changes to Seasonline are recorded here. Versions follow
semantic versioning; the version in `pyproject.toml` and
`seasonline.__version__` move together with release tags.

## 0.1.0 — unreleased

First foundation release.

- Spec-driven entities (35) deriving DDL, validation, generic CLI verbs and
  the generated command index (258 commands).
- Eligibility rules: registration windows, age bands, roster limits,
  double registration, suspension blocks, youth consent.
- Fixture scheduling with venue/team/rest-day conflicts, round-robin
  generation, postponement/rescheduling, venue pitch bookings, matchday
  readiness gate.
- Results, match events, forfeits, and standings with the full tiebreak
  chain (points, head-to-head, difference, disciplinary).
- Discipline cases, suspensions, fines, points deductions and appeals.
- Playoff brackets seeded from live standings with winner advancement.
- Fees and payments: instalment generation for teams and players, FIFO
  allocation, reversals, credit notes, monthly late fees, arrears.
- Officials with qualification/affiliation/double-booking conflicts and
  fee-plus-travel completion.
- Communications, transfers, waitlist offers, document expiry sweep,
  medical clearances, awards, kit stock, incidents and tasks.
- Declared report catalogue (23), integrity checks (20), JSON
  export/import with per-row savepoints, verified backup/restore,
  hash-chained audit log.
- structlog/Sentry/Prometheus observability with localhost health and
  metrics endpoints.
