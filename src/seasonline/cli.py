"""Thin CLI: parse, gate by role, dispatch, render, map exit codes.

All rules live in domain modules.  Generic entity verbs derive their flags
from specs; domain verbs derive theirs from the registry.  Money flags are
parsed to exact cents here at the edge; dates/times stay strings for domain
validation so error codes stay stable.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time as time_module
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from seasonline import __version__, observability, portability, seed
from seasonline.cli_handlers import HANDLERS
from seasonline.cli_registry import ROLE_RANK, Arg, Verb, all_verbs
from seasonline.errors import InputError, RefusalError, SeasonlineError
from seasonline.money import parse_cents
from seasonline.render import render_result
from seasonline.repository import Repository
from seasonline.specs import all_entities
from seasonline.specs import entity as lookup
from seasonline.store import Store


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _add_arg(parser: argparse.ArgumentParser, arg: Arg) -> None:
    flag = "--" + arg.name.replace("_", "-")
    if arg.kind == "bool":
        parser.add_argument(flag, dest=arg.name, action=argparse.BooleanOptionalAction,
                            default=arg.default, help=arg.help)
    if arg.kind == "int":
        parser.add_argument(flag, dest=arg.name, type=int, required=arg.required,
                            default=arg.default, help=arg.help)
    if arg.kind not in ("bool", "int"):
        parser.add_argument(flag, dest=arg.name, required=arg.required,
                            default=arg.default, help=arg.help)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="seasonline", description=__doc__)
    parser.add_argument("--db", default=os.environ.get("SEASONLINE_DB", "seasonline.db"))
    parser.add_argument("--actor", default=os.environ.get("SEASONLINE_ACTOR", "operator"))
    parser.add_argument("--role", choices=tuple(ROLE_RANK),
                        default=os.environ.get("SEASONLINE_ROLE", "operator"))
    parser.add_argument("--json", action="store_true", help="render JSON")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="verb", required=True)
    groups: dict[str, Any] = {}

    entity_names = {entity_spec.name for entity_spec in all_entities()}
    for verb in all_verbs():
        parts = verb.name.split(" ")
        generic = len(parts) > 1 and parts[0] in entity_names \
            and not verb.handler
        if not generic:
            leaf = (sub.add_parser(parts[0], help=verb.summary)
                    if len(parts) == 1 else
                    _group_parser(sub, groups, parts[0]).add_parser(
                        " ".join(parts[1:]), help=verb.summary))
            leaf.set_defaults(verb_name=verb.name)
            for arg in verb.args:
                _add_arg(leaf, arg)

    for entity_spec in all_entities():
        group = _group_parser(sub, groups, entity_spec.name)
        add = group.add_parser("add", help=f"Create a {entity_spec.name}")
        add.set_defaults(verb_name=f"{entity_spec.name} add")
        for item in entity_spec.writable_fields():
            _add_arg(add, Arg(item.name, kind=_flag_kind(item.kind),
                              required=item.required, default=None))
        listing = group.add_parser("list", help=f"List {entity_spec.name} rows")
        listing.set_defaults(verb_name=f"{entity_spec.name} list")
        listing.add_argument("--status")
        listing.add_argument("--limit", type=int)
        show = group.add_parser("show", help=f"Show one {entity_spec.name}")
        show.set_defaults(verb_name=f"{entity_spec.name} show")
        show.add_argument("id", type=int)
        update = group.add_parser("update", help=f"Update a {entity_spec.name}")
        update.set_defaults(verb_name=f"{entity_spec.name} update")
        update.add_argument("id", type=int)
        for item in entity_spec.writable_fields():
            _add_arg(update, Arg(item.name, kind=_flag_kind(item.kind)))
        transition = group.add_parser("transition",
                                      help=f"Move a {entity_spec.name} through its lifecycle")
        transition.set_defaults(verb_name=f"{entity_spec.name} transition")
        transition.add_argument("id", type=int)
        transition.add_argument("--to", required=True, dest="to_status")
        transition.add_argument("--reason", default="")
    return parser


def _group_parser(sub: Any, groups: dict[str, Any], name: str) -> Any:
    """Subparsers for one command group, created once per parser build.

    The cache is local to ``build_parser`` so repeated builds in one
    process (tests, embeddings) never share stale argparse state.
    """
    if name not in groups:
        group = sub.add_parser(name, help=f"{name} commands")
        groups[name] = group.add_subparsers(dest=f"{name}_verb", required=True)
    return groups[name]


def _flag_kind(kind: str) -> str:
    return {"ref": "int", "choice": "text"}.get(kind, kind)


def _verb_for(name: str) -> Verb:
    for verb in all_verbs():
        if verb.name == name:
            return verb
    raise InputError("verb_unknown", f"unknown command {name!r}")


def _convert_args(verb: Verb, namespace: argparse.Namespace) -> dict[str, Any]:
    args: dict[str, Any] = {}
    for arg in verb.args:
        value = getattr(namespace, arg.name, None)
        if value is not None and arg.kind == "cents":
            value = parse_cents(str(value), field=arg.name)
        args[arg.name] = value
    return args


def _namespace_payload(namespace: argparse.Namespace, spec: Any) -> dict[str, Any]:
    """Writable fields the operator actually supplied, as a payload.

    Generic add and update read the same namespace the same way: a flag
    left unset (None) is absent, never a null write, so defaults and
    existing values survive untouched.
    """
    return {item.name: getattr(namespace, item.name)
            for item in spec.writable_fields()
            if getattr(namespace, item.name, None) is not None}


def _generic(repo: Repository, verb_name: str, namespace: argparse.Namespace,
             actor: str, at: str) -> Any:
    entity_name, action = verb_name.rsplit(" ", 1)
    spec = lookup(entity_name)
    if spec.domain_managed and (action == "update"
            or (action == "add" and not spec.generic_create)):
        raise RefusalError("domain_managed_write",
            f"{entity_name} is domain-managed; use its domain verbs")
    if action == "add":
        return repo.create(entity_name, _namespace_payload(namespace, spec), actor=actor, at=at)
    if action == "list":
        return repo.list_rows(entity_name, status=namespace.status, limit=namespace.limit)
    if action == "show":
        return repo.get(entity_name, namespace.id)
    if action == "update":
        payload = _namespace_payload(namespace, spec)
        if not payload:
            raise InputError("update_empty", "no fields given to update")
        return repo.update(entity_name, namespace.id, payload, actor=actor, at=at)
    if action == "transition":
        return repo.transition(entity_name, namespace.id, namespace.to_status,
                               actor=actor, at=at, reason=namespace.reason or "")
    raise InputError("verb_unknown", f"unknown command {verb_name!r}")


def _health_payload(repo: Repository) -> dict[str, Any]:
    counts = {spec.name: repo.count(spec.name) for spec in all_entities()}
    return observability.health_payload(True, repo.store.schema_version(), counts)


def _metrics_serve(args: dict[str, Any], db_path: str) -> dict[str, Any]:
    """Serve health/metrics until interrupted.

    The payload is computed per request from a fresh store: counts
    stay live, and the handler thread never touches the CLI thread's
    sqlite connection.
    """
    def live_payload() -> dict[str, Any]:
        with Store.open(db_path) as fresh_store:
            return _health_payload(Repository(fresh_store))

    server = observability.serve_metrics(live_payload, port=args.get("port"))
    print(f"serving /healthz and /metrics on {server.server_address}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
    return {"stopped": True}


def _audit_list(repo: Repository, args: dict[str, Any]) -> Any:
    clauses = ""
    params: list[object] = []
    if args.get("actor_name"):
        clauses = " WHERE actor = ?"
        params.append(args["actor_name"])
    params.append(args.get("limit") or 50)
    return repo.store.query("SELECT id, at, actor, action, entity, entity_id, detail"
        f" FROM audit_log{clauses} ORDER BY id DESC LIMIT ?", params)


def _admin(repo: Repository, verb: Verb, args: dict[str, Any],
           actor: str, at: str, db_path: str) -> Any:
    name = verb.handler
    if name == "init":
        return {"database": db_path, "schema_version": repo.store.schema_version(),
                "entities": len(all_entities())}
    if name == "health":
        return _health_payload(repo)
    if name == "metrics_serve":
        return _metrics_serve(args, db_path)
    if name == "seed_demo":
        return seed.seed_demo(repo, actor=actor, at=at)
    if name == "backup":
        return portability.backup_database(repo.store, Path(args["path"]))
    if name == "restore":
        return portability.restore_database(Path(args["path"]), Path(db_path))
    if name == "audit_verify":
        ok, rows, head = repo.store.verify_audit_chain()
        if not ok:
            raise RefusalError("audit_chain_broken", f"audit chain breaks at row {rows}")
        return {"ok": ok, "rows": rows, "head": head}
    if name == "audit_list":
        return _audit_list(repo, args)
    if name == "commands":
        return [{"command": verb.name, "role": verb.role, "summary": verb.summary}
                for verb in all_verbs()]
    raise InputError("verb_unknown", f"unknown command {verb.name!r}")


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    namespace = parser.parse_args(argv)
    verb = _verb_for(namespace.verb_name)
    actor = (namespace.actor or "").strip()
    if not actor:
        print("error: actor_required: --actor must not be blank", file=sys.stderr)
        return 2
    if ROLE_RANK[namespace.role] < ROLE_RANK[verb.role]:
        print(f"error: role_forbidden: {verb.name} needs role {verb.role},"
              f" asserted role is {namespace.role}", file=sys.stderr)
        return 1
    log = observability.configure_logging()
    started = time_module.monotonic()
    store: Store | None = None
    try:
        store = Store.open(namespace.db)
        repo = Repository(store)
        at = _now()
        if verb.handler in HANDLERS:
            result = HANDLERS[verb.handler](repo, _convert_args(verb, namespace), actor, at)
        if verb.handler and verb.handler not in HANDLERS:
            result = _admin(repo, verb, _convert_args(verb, namespace), actor, at, namespace.db)
        if not verb.handler:
            result = _generic(repo, verb.name, namespace, actor, at)
    except SeasonlineError as exc:
        observability.record_command(verb.name, "refused", time_module.monotonic() - started)
        log.warning("command_refused", verb=verb.name, code=exc.code)
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    except sqlite3.Error as exc:
        observability.record_command(verb.name, "storage", time_module.monotonic() - started)
        print(f"error: storage_error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        observability.record_command(verb.name, "io", time_module.monotonic() - started)
        print(f"error: io_error: {exc}", file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()
    observability.record_command(verb.name, "ok", time_module.monotonic() - started)
    log.info("command_ok", verb=verb.name, actor=actor)
    print(render_result(result, as_json=namespace.json))
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
