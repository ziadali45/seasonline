# Security

Seasonline is a single-tenant local tool. Its trust model is explicit:

- **Roles are asserted, not authenticated.** `--role operator|supervisor|
  admin` gates which verbs run and `--actor` attributes every mutation in
  the hash-chained audit log. Anyone who can run the CLI can assert any
  role; protect the database file with filesystem permissions if that
  matters. Do not expose the CLI to untrusted users.
- **Metrics bind localhost.** `metrics serve` listens on 127.0.0.1 by
  default (`SEASONLINE_METRICS_HOST`/`SEASONLINE_METRICS_PORT` override).
  `/healthz` and `/metrics` are unauthenticated by design for local
  scraping; do not bind them to a public interface without a proxy.
- **Secrets are env-only.** Sentry activates only when
  `SEASONLINE_SENTRY_DSN` is set in the environment. No secret is accepted
  as a flag, stored in the database, or written to logs/exports.
- **Files are private by default.** The database, backups and export
  bundles are created chmod 0600. Restore refuses a backup whose audit
  chain does not verify, so a tampered backup cannot silently replace live
  data.
- **Input is refused, not repaired.** Unknown fields, fractional cents,
  impossible dates and out-of-range values raise typed errors. SQL uses
  bound parameters only; identifiers come from the spec allowlist.

Report vulnerabilities to the repository owner through the hosting
platform's private reporting channel.
