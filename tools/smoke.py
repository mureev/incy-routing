"""Verify one served generation through the same HTTP prefix as the phone."""

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime, timedelta
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from incy_routing import build
from incy_routing.profiles import PROFILES


class CheckFailed(ValueError):
    """A safe, fixed diagnostic with no response data."""


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise CheckFailed("unexpected redirect")


def verify(get, revision: str, since: datetime | None = None) -> str:
    if get("healthz") != b"ok\n":
        raise CheckFailed("liveness check failed")
    for _ in range(2):
        before = get("status")
        status = json.loads(before)
        if status["build"] != revision:
            raise CheckFailed("unexpected service revision")
        if status["stale"] is not False or status["last_error"] is not None:
            raise CheckFailed("stale profiles or failed refresh")
        success = status["last_success"]
        if not success or status["last_attempt"] != success:
            raise CheckFailed("no confirmed successful refresh")
        timestamp = datetime.strptime(success, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        now = datetime.now(UTC)
        if not now - timedelta(hours=50) <= timestamp <= now or (since and timestamp <= since):
            raise CheckFailed("no successful build in the requested interval")
        if set(status["profiles"]) != {p["slug"] for p in PROFILES}:
            raise CheckFailed("unexpected profile set")
        for spec in PROFILES:
            slug = spec["slug"]
            body = get(f"{slug}.json")
            meta = status["profiles"][slug]
            if hashlib.sha256(body).hexdigest() != meta["sha256"]:
                break
            profile = json.loads(body)
            if build.check(slug, profile, spec["expect"], spec["name"]):
                raise CheckFailed(f"{slug}: unexpected profile policy")
            if (
                meta["name"] != spec["name"]
                or meta["last_updated"] != profile["LastUpdated"]
                or meta["bytes"] != len(body)
            ):
                raise CheckFailed(f"{slug}: incorrect metadata")
        else:
            if get("status") == before:
                return success
    raise CheckFailed("profile bytes or generation changed during verification")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="public HTTPS prefix or local HTTP address")
    parser.add_argument("revision", help="expected full build SHA")
    parser.add_argument(
        "--since", help="require a successful build started after this UTC timestamp (YYYY-MM-DDTHH:MM:SSZ)"
    )
    parser.add_argument("--environment", choices=("local", "ci", "staging", "production"), required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.revision):
        parser.error("expected a full commit SHA")
    label = f"smoke {datetime.now(UTC).isoformat()} environment={args.environment} build={args.revision}"
    opener = build_opener(DirectOnly())

    def get(path):
        with opener.open(f"{args.base.rstrip('/')}/{path}", timeout=15) as response:
            if response.status != 200:
                raise CheckFailed("unexpected HTTP status")
            return response.read()

    try:
        base = urlsplit(args.base)
        if not base.hostname or base.username is not None or base.query or base.fragment:
            raise CheckFailed("expected a URL prefix without credentials, query or fragment")
        if base.scheme != "https" and not (
            base.scheme == "http" and base.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise CheckFailed("use HTTPS or loopback HTTP")
        since = datetime.strptime(args.since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) if args.since else None
        success = verify(get, args.revision, since)
    except CheckFailed as exc:
        print(f"{label} failed: {exc}", file=sys.stderr)
        return 1
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as exc:
        # The URL may contain a private path. Do not copy it or upstream data into CI logs.
        print(f"{label} failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    print(f"{label} passed profiles=3 last_success={success}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
