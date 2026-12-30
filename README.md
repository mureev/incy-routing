<!-- last_reviewed: 2026-12-30 -->
# Split routing for INCY

Keep your tunnel on and choose which connections use it. Run this service on
your own server to turn [Shadowrocket rules](https://github.com/misha-tgshv/shadowrocket-configuration-file)
into three [INCY](https://github.com/INCY-DEV/incy-platforms) profiles. The
server rebuilds them daily. Your phone fetches the profile you choose.

You need a working tunnel in INCY, Docker and an HTTPS address your phone can
reach. This project provides routing rules only. It does not carry your traffic
or supply a VPN account.

## Choose a profile

| Name in INCY | When to use it | Unmatched traffic | File |
|---|---|---|---|
| **RU direct** | Send Russian services, banks and Russian IPs direct. Community proxy rules take priority where supported. | Tunnel | `ru-direct.json` |
| **Blocked only** | Tunnel only destinations on the proxy lists. An unlisted site can see your direct IP. | Direct | `blocked-only.json` |
| **SR geo (literal)** | Follow the source geo policy. A Russian service with a foreign IP can go through the tunnel. | Tunnel | `sr-geo-literal.json` |

Start with **RU direct** if you want Russian services to work directly even
when they use foreign hosting. IP checkers can go direct too. One IP check
cannot tell you how other sites are routed.

## Run locally

```sh
set -eu
docker run -d --name incy-routing -p 127.0.0.1:8080:8080 -v incy-routing:/data \
  --read-only --tmpfs /tmp --cap-drop ALL ghcr.io/mureev/incy-routing:master
echo "Container started. Check the first build below."
```

The published image targets Linux amd64. Use curl for the checks below.
The first build downloads lists and geodata. While it runs, `/healthz` can return 200 and a profile can return 503.

```sh
set -eu
base=http://127.0.0.1:8080
curl -fsS "$base/status"
profile=$(curl -fsS "$base/ru-direct.json")
printf '%s\n' "$profile" | grep -F '"Name": "RU direct"'
echo "RU direct is available"
```

Check that `last_success` has a timestamp, `last_error` is null, `stale`
is false and all three profiles are present. If a request fails, check
`docker logs incy-routing` and [recovery steps](DEPLOY.md) before retrying.

## Import

Put the service behind an HTTPS reverse proxy. Strip the public path prefix
when forwarding to the container. On your phone, open the HTTPS profile URL
first. Check that you receive the same JSON and name. Then open this link
with your own host, path and chosen filename:

```text
incy://autorouting/onadd/https://example.org/routing/ru-direct.json
```

Check the active name in INCY. Importing the same name can update an existing
profile. Keep a copy of any custom settings. Check the refresh interval in the
app and verify the next refresh updates the same entry.

For **RU direct**, compare the route for `gosuslugi.ru` (direct) with
`github.com` (tunnel with a foreign IP). Check the selected outbound in
client diagnostics or on your own tunnel. For an overlap such as
`seasonvar.ru`, the proxy rule wins only if the client follows `RouteOrder`.
Record the app version and repeat after refresh. A successful download or
Xray test alone cannot establish what the phone did.

## Main flows

- **F1 · Import.** A user [chooses a profile](#choose-a-profile) and opens
  the [HTTPS subscription](#import). INCY applies the rules using its own
  DNS and geodata. See [policy and limitations](DECISIONS.md).
- **F2 · Refresh.** The daily job [builds a generation](#how-a-build-works).
  A failed candidate leaves the previous profiles available. The next
  client refresh fetches the published rules. See [operations](#operations).

## Operations

[Check a deployment or roll back](DEPLOY.md). Inspect `last_error` even when
`stale` is false. A failed refresh can leave a recent generation online.
For a one-time import, see `python -m incy_routing.convert --help`.
Use `--strict` to stop on failed downloads. The resulting `<slug>.deeplink`
does not enable automatic updates.

| Endpoint | |
|---|---|
| `GET /<slug>.json` | a profile with `ETag`, `Last-Modified`, `Cache-Control: no-cache` |
| `GET /status` | build, last attempt and success, `stale`, what is published |
| `GET /healthz` | 200 while the process is up, and nothing more |

Other GET paths return 404. HEAD returns the same headers without a body.

| Environment | Default | |
|---|---|---|
| `INCY_BUILD_AT` | `01:45` | daily build, UTC (04:45 in Moscow, after the lists' 03:00 rebuild) |
| `INCY_JITTER_MIN` | `15` | up to this many minutes added at random |
| `INCY_STALE_HOURS` | `50` | `/status` says `stale` past this |
| `INCY_DATA_DIR` | `/data` | state, cache, geo files, published profiles |
| `INCY_PORT` | `8080` | |
| `INCY_SOURCE` | misha's repo | HTTPS source or local config directory. [Source policy](DECISIONS.md#13-keep-remote-dependencies-inside-the-configured-sources) |
| `INCY_MIRROR` | — | read lists from `<dir>/<host>/<path>`. For offline use also disable geo refresh |
| `INCY_XRAY` | `xray` | Xray executable. The image includes the checksum-pinned version used by the routing suite. |
| `INCY_GEO_REFRESH` | `1` | `0`: use files already in `<data>/geo` |

If a local profile fails the basic checks, its URL returns 503 and `/status` reports `stale`.
Other valid profiles stay available. The next successful build repairs the damaged profile.
The service checks for missing or damaged profiles at startup and retries failed builds hourly up to five times.

## How a build works

1. [Translate](incy_routing/convert.py) the source configs and rule lists.
   RU direct and SR geo use `sr_ru_geo.conf`. Blocked only uses
   `sr_ru_basic.conf` and adds `geoip:telegram` for Telegram IPs.
   The converter reports unsupported port, ASN, user agent and proxy group
   rules. Voice calls can behave differently from Shadowrocket.
2. Check tags against [Loyalsoldier geodata](https://github.com/Loyalsoldier/v2ray-rules-dat)
   and remove redundant entries. A phone may have different geodata.
3. Check required routes, order and DNS strategy against [each profile's
   policy](incy_routing/profiles.py). Xray must load all three candidates.
4. Switch the whole generation with one atomic rename. Keep `LastUpdated`
   stable when rules are unchanged. Changed rules get a strictly newer
   timestamp, even if the server clock moves backwards.

## Development

Use Python 3.12+ and a clean virtual environment. For the routing suite use
Linux x86-64. The first run downloads pinned binaries and geodata.

```sh
set -eu
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --no-deps -r requirements-dev.lock
make check
python -I -m unittest discover -s ci
echo "Local checks passed"
```

`make routing` checks 72 destinations on Xray v26.12.22 and v26.9.9.
`make canary` uses current upstream lists and geodata. See [the contributor
guide](AGENTS.md), [delivery](DEPLOY.md) and [security reporting](SECURITY.md).

## Consumers & Dependencies

INCY reads the JSON profiles. The server uses the Python standard library and
Xray for validation. Upstream maintainers control the lists and geodata.

### Credits

- **Configs and lists:** [misha-tgshv/shadowrocket-configuration-file](https://github.com/misha-tgshv/shadowrocket-configuration-file)
  and the «Про Shadowrocket на русском» community.
- **More lists:** [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script) and
  [toneywhitez/zkeen_rules](https://github.com/toneywhitez/zkeen_rules).
- **Geo data:** [Loyalsoldier/v2ray-rules-dat](https://github.com/Loyalsoldier/v2ray-rules-dat).
- **Routing core:** [Xray-core](https://github.com/XTLS/Xray-core).
- **Profile format:** [INCY's documentation](https://github.com/INCY-DEV/incy-docs).

Upstream authors retain rights to their lists.

## Legal

This publishes routing rules built from public lists. It runs no VPN, provides no servers and grants access to
nothing. Whether and how you use a VPN is yours to decide under your local law.

[MIT](LICENSE).
