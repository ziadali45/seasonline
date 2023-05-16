import json
import threading
import urllib.request

from seasonline import observability, render


def test_render_rows_table() -> None:
    output = render.render_rows([
        {"team": "Alpha", "points": 3, "zone": None},
        {"team": "Beta", "points": 1, "zone": "relegation"},
    ])
    lines = output.splitlines()
    assert lines[0].startswith("team")
    assert "Alpha" in lines[2] and lines[2].rstrip().endswith("-")
    assert "relegation" in lines[3]
    assert render.render_rows([]) == "(no rows)"


def test_render_result_json_and_nested() -> None:
    payload = {"status": "ok", "entities": {"team": 4, "league": 1}}
    assert json.loads(render.render_result(payload, as_json=True)) == payload
    human = render.render_result(payload, as_json=False)
    assert "status" in human and "entities:" in human and "team" in human
    assert render.render_result([], as_json=False) == "(empty)"
    assert render.render_value(True) == "yes"
    assert render.render_value(False) == "no"
    assert render.money_cell(1234) == "12.34"


def test_health_payload_and_metrics() -> None:
    payload = observability.health_payload(True, 5, {"team": 4})
    assert payload == {
        "status": "ok", "service": "seasonline",
        "schema_version": 5, "entities": {"team": 4},
    }
    degraded = observability.health_payload(False, 5, {})
    assert degraded["status"] == "degraded"
    observability.record_command("standings", "ok", 0.01)


def test_metrics_server_healthz_and_404() -> None:
    server = observability.serve_metrics(
        lambda: {"status": "ok"}, host="127.0.0.1", port=0
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/healthz", timeout=5
        ) as response:
            assert response.status == 200
            assert json.loads(response.read()) == {"status": "ok"}
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/metrics", timeout=5
        ) as response:
            body = response.read().decode()
            assert "seasonline_commands_total" in body
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/nope", timeout=5
            )
            raise AssertionError("expected 404")
        except urllib.error.HTTPError as error:
            assert error.code == 404
    finally:
        server.shutdown()
        server.server_close()
