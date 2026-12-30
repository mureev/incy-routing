<!-- last_reviewed: 2026-12-30 -->
# Split routing for INCY

**Purpose.** Self-host three daily routing profiles for [INCY](https://github.com/INCY-DEV/incy-platforms).
Your existing tunnel carries traffic. This service only serves rules.

## Development

Read [AGENTS.md](AGENTS.md) before editing. Keep profile names and paths stable. Work on a branch. Merging
into `master` starts [deployment](DEPLOY.md).

Run these checks from the repository root with Python 3.12+.

```sh
set -eu
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --no-deps -r requirements-dev.lock
make check
python -I -m unittest discover -s ci
echo "Local checks passed"
```

For routing changes run `make routing` on Linux x86-64. It downloads pinned geodata and tests 72
destinations on two Xray versions. Use `make canary` separately for current upstream data.

## Main flows

- **F1 · Import.** Choose a profile, [start the service](#run-locally) and
  [subscribe in INCY](#import). The phone applies its own DNS and geodata.
- **F2 · Refresh.** The daily job [validates all three profiles](#how-a-build-works).
  A rejected build leaves the last good generation online. INCY fetches the
  selected profile on its own schedule.

## Choose a profile

| Name in INCY | Routing rule | Unmatched traffic | File |
|---|---|---|---|
| **RU direct** | Russian services, banks and Russian IPs direct | Tunnel | `ru-direct.json` |
| **Blocked only** | Only listed destinations use the tunnel | Direct | `blocked-only.json` |
| **SR geo (literal)** | Decide by resolved IP for unlisted names | Tunnel | `sr-geo-literal.json` |

Start with **RU direct** for Russian services hosted abroad. With **Blocked only**, unlisted sites can see
your direct IP.

## Run locally

Use Docker on Linux amd64. The first build downloads lists and geodata.

```sh
set -eu
docker run -d --name incy-routing -p 127.0.0.1:8080:8080 -v incy-routing:/data \
  --read-only --tmpfs /tmp --cap-drop ALL ghcr.io/mureev/incy-routing:master
base=http://127.0.0.1:8080
attempt=0
until profile=$(curl -fs --max-time 10 "$base/ru-direct.json"); do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then docker logs --tail 10 incy-routing; exit 1; fi
  sleep 5
done
printf '%s\n' "$profile" | grep -F '"Name": "RU direct"'
curl -fsS "$base/status"
```

Expect three profiles, a recent `last_success`, `last_error: null` and `stale: false`. During startup
`/healthz` can return 200 while profiles return 503. If startup takes longer, inspect
`docker logs incy-routing` and repeat only the requests.

## Import

Serve the container through an HTTPS proxy that strips the public prefix. On the phone, check the profile
URL returns JSON. Open this link with your own host, path and filename. Back up custom settings first.
Import can replace a profile with the same name and activate it.

```text
incy://autorouting/onadd/https://example.org/routing/ru-direct.json
```

### Device checklist

1. Record the INCY version and active profile name.
2. For RU direct, check client diagnostics or your tunnel logs for `gosuslugi.ru` (direct),
   `github.com` (tunnel with a foreign IP) and `seasonvar.ru` (proxy if INCY honors `RouteOrder`).
3. After a rule change, confirm the same entry updates and repeat the checks.

## Operations

[Check all profiles](DEPLOY.md#check-all-profiles) with `tools/smoke.py`. After the next refresh, use
`--since` with the rollout time to exclude a previous generation. See [HTTP and configuration](DEPLOY.md#http-and-configuration),
[rollback](DEPLOY.md#rolling-back) and [security](SECURITY.md).

## How a build works

[Convert Shadowrocket lists](incy_routing/convert.py), prune redundant rules, check
[policy](incy_routing/profiles.py) and load each candidate in Xray. One atomic rename publishes the set.
Only changed rules advance `LastUpdated`. [Unsupported rules](DECISIONS.md) include voice-call ports.

## Consumers & Dependencies

INCY reads JSON. The service uses Python’s standard library, Xray and
[upstream lists and geodata](DECISIONS.md#credits). [MIT](LICENSE). Upstream authors retain rights to their lists. Check local
requirements before using a VPN.
