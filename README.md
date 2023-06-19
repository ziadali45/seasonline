# Seasonline

Sports league and tournament operations from the command line: leagues and
divisions, teams and player registrations with eligibility rules, fixtures
with venue/team/official conflict checks, results and standings with a full
tiebreak chain, discipline and suspensions, playoffs, and fees with payment
allocation. Data lives in a local SQLite database; every mutation is audited
with a required actor and a hash-chained audit log.

## Quick start

```sh
uv sync --extra dev
uv run seasonline --db league.db --actor secretary init
uv run seasonline --db league.db --actor secretary --role admin seed-demo
uv run seasonline --db league.db --actor secretary standings --division-id 1 --as-of 2026-09-30
uv run seasonline --db league.db --actor secretary health
```

## Catalogue

35 entities, 23 reports, 20 integrity checks, 263 commands.

The counts above are the canonical catalogue line; a drift-guard test compares
them with the live registries.

## Concepts

- Money is USD integer cents everywhere. Amounts typed at the CLI are parsed
  as exact decimals; fractional cents are refused, never rounded.
- Dates are explicit. Domain and report code never reads the wall clock;
  anything time-relative takes an `--as-of` date.
- Roles (`operator`, `supervisor`, `admin`) are asserted with `--role` for a
  single-tenant local tool. That is attribution, not authentication; see
  [SECURITY.md](SECURITY.md).
- Exit codes: `0` answered, `1` negative or partial outcome, `2` unusable
  input. Partial results are never reported as success.

## Documentation

- [docs/commands.md](docs/commands.md) — generated command index
- [docs/operations.md](docs/operations.md) — running a season end to end
- [docs/architecture.md](docs/architecture.md) — layering and invariants
- [SECURITY.md](SECURITY.md) — trust model and secret handling

## Container

```sh
docker compose up --build        # metrics + /healthz on 127.0.0.1:9464
docker compose run --rm seasonline --actor ops health
```

The image runs as a non-root user with the database on the `/data` volume.
Metrics bind localhost by default; compose widens the bind inside the
container only so the localhost-published port can reach it. See
[SECURITY.md](SECURITY.md) before exposing the port further.

## Development

```sh
uv run pytest
uv run ruff check src tests
uv run mypy
```
