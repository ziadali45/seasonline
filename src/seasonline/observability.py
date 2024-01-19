"""Logging, error tracking, metrics and the health endpoint.

structlog for structured logs, Sentry only when ``SEASONLINE_SENTRY_DSN`` is
set in the environment (secrets are env-only, never flags or files), and a
Prometheus registry exposed with ``/healthz`` on a localhost HTTP server.
The metrics endpoint is unauthenticated by design for a local tool and binds
127.0.0.1 unless the operator explicitly overrides the host.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import structlog
from prometheus_client import CollectorRegistry, Counter, Gauge, generate_latest

REGISTRY = CollectorRegistry()
COMMANDS = Counter(
    "seasonline_commands_total", "CLI commands executed", ["verb", "outcome"],
    registry=REGISTRY,
)
COMMAND_SECONDS = Gauge(
    "seasonline_last_command_seconds", "Duration of the last CLI command",
    registry=REGISTRY,
)
ENTITIES = Gauge(
    "seasonline_entities", "Rows per entity at last health check", ["entity"],
    registry=REGISTRY,
)

_configured = False


def configure_logging() -> structlog.stdlib.BoundLogger:
    global _configured
    # Rebind every call: the factory must write to the *current* sys.stderr,
    # not the stream captured at first configure (test capture, redirects).
    level = os.environ.get("SEASONLINE_LOG_LEVEL", "info").lower()
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        wrapper_class=structlog.make_filtering_bound_logger(
            {"debug": 10, "info": 20, "warning": 30, "error": 40}.get(level, 20)
        ),
    )
    if not _configured:
        dsn = os.environ.get("SEASONLINE_SENTRY_DSN", "").strip()
        if dsn:
            import sentry_sdk

            sentry_sdk.init(dsn=dsn, traces_sample_rate=0.0)
        _configured = True
    logger: structlog.stdlib.BoundLogger = structlog.get_logger("seasonline")
    return logger


def record_command(verb: str, outcome: str, seconds: float) -> None:
    COMMANDS.labels(verb=verb, outcome=outcome).inc()
    COMMAND_SECONDS.set(seconds)


def health_payload(store_ok: bool, schema_version: int, counts: dict[str, int]) -> dict[str, Any]:
    for entity, count in counts.items():
        ENTITIES.labels(entity=entity).set(count)
    return { "status": "ok" if store_ok else "degraded",
        "service": "seasonline",
        "schema_version": schema_version,
        "entities": counts,}


def make_handler(payload_fn: Any) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/healthz":
                body = json.dumps(payload_fn()).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
            if self.path == "/metrics":
                body = generate_latest(REGISTRY)
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
            if self.path not in ("/healthz", "/metrics"):
                body = b'{"error": "not found"}'
                self.send_response(404)
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            configure_logging().info("http", path=self.path)

    return Handler


def serve_metrics(payload_fn: Any, *, host: str | None = None,
                  port: int | None = None) -> ThreadingHTTPServer:
    bind_host = host or os.environ.get("SEASONLINE_METRICS_HOST", "127.0.0.1")
    bind_port = port if port is not None else int(
        os.environ.get("SEASONLINE_METRICS_PORT", "9464")
    )
    return ThreadingHTTPServer((bind_host, bind_port), make_handler(payload_fn))
