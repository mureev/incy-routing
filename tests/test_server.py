"""What the service answers, and when it builds."""

from __future__ import annotations

import http.client
import json
import threading
from datetime import UTC, datetime

import pytest

from incy_routing import build
from incy_routing.server import Service, serve

from conftest import SOURCE


@pytest.fixture
def service(data_dir, mirror, rule_validator):
    build.run(data_dir, source=SOURCE, mirror=mirror, geo_refresh=False, log=lambda m: None)
    return Service(data_dir, source=SOURCE, mirror=mirror, geo_refresh=False)


@pytest.fixture
def client(service):
    httpd = serve(service, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def request(method, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        return resp, body

    yield request
    httpd.shutdown()


def test_f1_serves_each_profile_as_json(client):
    for slug, name in [
        ("ru-direct", "RU direct"),
        ("blocked-only", "Blocked only"),
        ("sr-geo-literal", "SR geo (literal)"),
    ]:
        resp, body = client("GET", f"/{slug}.json")
        assert resp.status == 200
        assert resp.getheader("Content-Type") == "application/json; charset=utf-8"
        assert resp.getheader("Cache-Control") == "no-cache"
        assert json.loads(body)["Name"] == name


def test_revalidation_answers_304(client):
    resp, _ = client("GET", "/ru-direct.json")
    resp2, body2 = client("GET", "/ru-direct.json", {"If-None-Match": resp.getheader("ETag")})
    assert resp2.status == 304 and body2 == b""


def test_head_has_no_body(client):
    resp, body = client("HEAD", "/ru-direct.json")
    assert resp.status == 200 and body == b"" and int(resp.getheader("Content-Length")) > 1000


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/public/ru-direct.json",
        "/../status.json",
        "/.ru-direct.json.tmp",
        "/ru-direct.deeplink",
        "/status.json",
        "/geo/geosite.dat",
        "/nope.json",
    ],
)
def test_nothing_else_is_served(client, path):
    resp, _ = client("GET", path)
    assert resp.status == 404


def test_only_reads_are_allowed(client):
    resp, _ = client("POST", "/ru-direct.json")
    assert resp.status == 405


def test_health_and_status(client):
    resp, body = client("GET", "/healthz")
    assert resp.status == 200 and body == b"ok\n"
    resp, body = client("GET", "/status")
    status = json.loads(body)
    assert status["stale"] is False and status["last_error"] is None
    assert set(status["profiles"]) == {"ru-direct", "blocked-only", "sr-geo-literal"}
    assert status["profiles"]["ru-direct"]["name"] == "RU direct"


def test_the_server_names_itself_and_nothing_more(client):
    resp, _ = client("GET", "/healthz")
    assert resp.getheader("Server") == "incy-routing"


class TestSchedule:
    def test_next_run_is_today_or_tomorrow_at_the_set_time(self, service):
        service.jitter_min = 0
        assert service.next_run(datetime(2026, 10, 2, 0, 30, tzinfo=UTC)) == datetime(2026, 10, 2, 1, 45, tzinfo=UTC)
        assert service.next_run(datetime(2026, 10, 2, 1, 45, tzinfo=UTC)) == datetime(2026, 10, 3, 1, 45, tzinfo=UTC)

    def test_a_fresh_build_is_not_rebuilt_on_start(self, service):
        assert service.needs_build_on_start() is False

    def test_an_empty_data_dir_builds_on_start(self, tmp_path):
        assert Service(tmp_path).needs_build_on_start() is True

    def test_a_day_old_success_builds_on_start(self, service, data_dir):
        status = json.loads((data_dir / "status.json").read_text())
        status["last_success"] = "2026-01-01T00:00:00Z"
        (data_dir / "status.json").write_text(json.dumps(status))
        assert service.needs_build_on_start() is True


@pytest.mark.parametrize("record", [[], {"last_success": "yesterday"}, {"last_success": 42}])
def test_bad_status_recovers_on_start(service, data_dir, record):
    (data_dir / "status.json").write_text(json.dumps(record))
    assert service.needs_build_on_start()
    assert service.status()["stale"]
    assert service.build_now()["error"] is None
    assert not service.needs_build_on_start()


@pytest.mark.parametrize("body", [b"{", b"[]", pytest.param(b"[" * 10000 + b"]" * 10000, id="deep")])
def test_corrupt_profile_is_rebuilt(service, data_dir, client, body):
    (data_dir / "current" / "ru-direct.json").write_bytes(body)
    assert service.needs_build_on_start()
    status = service.status()
    assert status["stale"]
    assert "ru-direct" not in status["profiles"]
    assert client("GET", "/ru-direct.json")[0].status == 503
    assert service.build_now()["error"] is None
    assert not service.status()["stale"]
    assert json.loads(client("GET", "/ru-direct.json")[1])["Name"] == "RU direct"


def test_f2_failed_refresh_keeps_valid_profiles_and_retries(service, data_dir, client, mirror):
    good, body = client("GET", "/blocked-only.json")
    path = data_dir / "current" / "ru-direct.json"
    original = path.read_bytes()
    path.write_bytes(original.replace(b"RU direct", b"RU broken"))
    service.mirror = mirror / "unavailable"
    assert service.build_now()["error"]
    assert client("GET", "/ru-direct.json")[0].status == 503
    response, unchanged = client("GET", "/blocked-only.json")
    assert response.status == 200 and unchanged == body
    assert response.getheader("ETag") == good.getheader("ETag")
    service.mirror = mirror
    assert service.build_now()["error"] is None
    assert client("GET", "/ru-direct.json")[0].status == 200
    assert not service.status()["stale"]


def test_scheduler_retries_after_status_write_failure(service, data_dir, monkeypatch):
    (data_dir / "status.json").unlink()
    write = build._write_status
    waits = []

    def fail_write(*args):
        raise OSError("no space left")

    def wait(seconds):
        waits.append(seconds)
        monkeypatch.setattr(build, "_write_status", write)
        return len(waits) == 2

    monkeypatch.setattr(build, "_write_status", fail_write)
    monkeypatch.setattr(service.stop, "wait", wait)
    service.schedule()
    assert waits[0] == 3600
    assert not service.status()["stale"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("DirectIp", None),
        ("BlockSites", [{}]),
        ("LastUpdated", "²"),
        ("LastUpdated", "9" * 100),
    ],
)
def test_bad_field_is_replaced_on_rebuild(service, data_dir, field, value):
    path = data_dir / "current" / "blocked-only.json"
    data = json.loads(path.read_bytes())
    data[field] = value
    path.write_text(json.dumps(data))
    assert service.needs_build_on_start()
    assert service.build_now()["error"] is None
    assert json.loads(path.read_bytes())[field] != value
    assert not service.needs_build_on_start()


@pytest.mark.parametrize(
    ("slug", "field", "value"),
    [
        ("ru-direct", "RouteOrder", None),
        ("ru-direct", "RouteOrder", "block-direct-proxy"),
        ("sr-geo-literal", "DomainStrategy", "AsIs"),
        ("blocked-only", "DomainStrategy", "IPIfNonMatch"),
        ("ru-direct", "ProxyIp", ["geoip:RU"]),
        ("blocked-only", "DirectIp", ["geoip:telegram"]),
        ("ru-direct", "BlockSites", ["geosite:category-ru"]),
    ],
)
def test_rejects_changed_routing_policy(client, data_dir, slug, field, value):
    path = data_dir / "current" / f"{slug}.json"
    profile = json.loads(path.read_bytes())
    if value is None:
        del profile[field]
    else:
        profile[field] = value
    path.write_text(json.dumps(profile))
    assert client("GET", f"/{slug}.json")[0].status == 503
    status = json.loads(client("GET", "/status")[1])
    assert status["stale"] and slug not in status["profiles"]
    assert len(status["profiles"]) == 2


def test_smoke_f1_checks_served_bytes_and_f2_requires_new_refresh(client, monkeypatch):
    from tools.smoke import verify

    monkeypatch.setenv("APP_BUILD", "candidate")

    def get(path):
        return client("GET", "/" + path)[1]

    stamp = verify(get, "candidate")
    with pytest.raises(ValueError, match="interval"):
        verify(get, "candidate", datetime.fromisoformat(stamp))
    with pytest.raises(ValueError, match="revision"):
        verify(get, "other")
    with pytest.raises(ValueError, match="bytes"):
        verify(lambda path: get(path) + (b" " if path.endswith(".json") else b""), "candidate")
    status = json.loads(get("status"))
    status["last_error"] = "download failed"
    with pytest.raises(ValueError, match="failed refresh"):
        verify(lambda path: json.dumps(status).encode() if path == "status" else get(path), "candidate")


def test_smoke_rechecks_when_the_generation_changes(client, monkeypatch):
    from tools.smoke import verify

    monkeypatch.setenv("APP_BUILD", "candidate")
    reads = 0

    def get(path):
        nonlocal reads
        body = client("GET", "/" + path)[1]
        if path == "status":
            reads += 1
            if reads == 1:
                return body + b" "
        return body

    assert verify(get, "candidate")
    assert reads == 4


@pytest.mark.parametrize(
    "changes",
    [
        {"stale": True},
        {"last_attempt": None},
        {"last_attempt": "2018-01-01T00:00:00Z", "last_success": "2018-01-01T00:00:00Z"},
    ],
)
def test_smoke_refuses_stale_or_incomplete_refresh(client, changes):
    from tools.smoke import CheckFailed, verify

    status = json.loads(client("GET", "/status")[1])
    status.update(changes)
    with pytest.raises(CheckFailed, match=r"interval|stale|refresh"):
        verify(
            lambda path: json.dumps(status).encode() if path == "status" else client("GET", "/" + path)[1],
            status["build"],
        )
