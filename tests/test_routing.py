"""DNS fixtures must exercise routing independently of the test runner's network."""

import json
from pathlib import Path

from incy_routing.xray import compile_profile
from tools.xray_check import fixture_hosts


def test_fixture_hosts_preserve_overrides_and_skip_ip_literals():
    names = ["мвд.рф", "habr.com", "example.org", "8.8.8.8", "::1"]
    hosts = fixture_hosts([{"dest": name} for name in names], {"xn--b1aew.xn--p1ai": "77.88.55.242",
                                                               "habr.com": "77.88.55.242"})
    assert hosts == {"xn--b1aew.xn--p1ai": "77.88.55.242", "habr.com": "77.88.55.242", "example.org": "1.1.1.1"}
    assert compile_profile({}, hosts)["dns"]["servers"] == ["127.0.0.1"]


def test_explicit_proxy_cases_cannot_pass_via_the_default_route():
    for slug in ("ru-direct", "sr-geo-literal"):
        spec = json.loads((Path(__file__).parent / "routing" / f"cases-{slug}.json").read_text())
        assert spec["hosts"]["habr.com"] == "77.88.55.242"
        assert any(case["dest"] == "habr.com" and case["expect"] == "proxy" for case in spec["cases"])
