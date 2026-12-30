"""Remote config data cannot select a local file or a new download origin."""

import io
from http.client import IncompleteRead
from urllib.request import Request

import pytest

from incy_routing import sources
from incy_routing.convert import Fetcher, main

BASE = "https://example.org/conf/main.conf"


@pytest.mark.parametrize(
    "ref",
    [
        "file:///example.list",
        "//other.example/list",
        "http://example.org/list",
        "https://example.org:444/list",
        "https://other.example@github.com/list",
    ],
)
def test_nested_origin_checked_before_download(monkeypatch, ref):
    fetch = Fetcher()
    monkeypatch.setattr(fetch, "_download", lambda url: pytest.fail("unexpected download"))
    with pytest.raises(ValueError, match="untrusted"):
        fetch.get(ref, BASE)


def test_remote_absolute_path_stays_remote_and_local_input_stays_local(tmp_path, monkeypatch):
    local = tmp_path / "example.list"
    local.write_text("local")
    fetch = Fetcher()
    monkeypatch.setattr(fetch, "_download", lambda url: "remote")
    assert fetch.get(str(local), BASE) == ("remote", "https://example.org" + str(local))
    assert fetch.get(local.name, str(tmp_path / "main.conf"))[0] == "local"


def test_redirect_policy_applies_on_every_hop():
    handler = sources.CheckedRedirect("github.com")
    req = Request("https://github.com/example")
    asset = handler.redirect_request(req, None, 302, "", {}, "https://release-assets.githubusercontent.com/file")
    with pytest.raises(ValueError, match="untrusted"):
        handler.redirect_request(asset, None, 302, "", {}, "https://other.example/file")


def test_mirror_rejects_escape_by_path_or_link(tmp_path):
    root = tmp_path / "mirror"
    root.mkdir()
    (root / "example.org").symlink_to(tmp_path, target_is_directory=True)
    fetch = Fetcher(mirror=root)
    for url in ("https://example.org/file", "https://github.com/../../file"):
        with pytest.raises(ValueError, match="outside mirror"):
            fetch.get(url)


@pytest.mark.parametrize("failure", [TimeoutError(), IncompleteRead(b"partial")])
def test_network_failure_uses_origin_once_but_policy_failure_never_retries(monkeypatch, failure):
    calls = []

    def download(url, timeout, origin):
        calls.append((url, timeout))
        if len(calls) == 1:
            raise failure
        return io.BytesIO(b"ok")

    monkeypatch.setattr(sources, "open_url", download)
    url = "https://cdn.jsdelivr.net/gh/example/lists@main/test.list"
    assert Fetcher().get(url, BASE)[0] == "ok"
    assert calls == [(url, 60), ("https://raw.githubusercontent.com/example/lists/main/test.list", 60)]

    def denied(url, timeout, origin):
        calls.append((url, timeout))
        raise ValueError("untrusted upstream URL")

    monkeypatch.setattr(sources, "open_url", denied)
    with pytest.raises(ValueError, match="untrusted"):
        Fetcher().get(url, BASE)
    assert len(calls) == 3


def test_nested_providers_can_return_to_configured_origin(monkeypatch):
    fetch = Fetcher(origin="example.org")
    monkeypatch.setattr(fetch, "_download", lambda url: "ok")
    _, included = fetch.get("https://github.com/example/config", BASE)
    assert fetch.get(BASE, included) == ("ok", BASE)
    handler = sources.CheckedRedirect(fetch.origin)
    req = handler.redirect_request(Request(included), None, 302, "", {}, BASE)
    assert req.full_url == BASE


def test_malformed_source_uses_cli_error(capsys):
    assert main(["https://[invalid", "--name", "test", "--slug", "test"]) == 2
    assert "config not loaded" in capsys.readouterr().err
