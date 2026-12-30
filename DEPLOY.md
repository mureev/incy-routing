# Delivery

Merge a reviewed pull request into `master` after the required checks pass.
CI publishes the image. The server independently decides whether to keep it.

## What a push does

1. **CI** (`.github/workflows/ci.yml`) requires four checks:
   - security scans and Docker base pins;
   - lint and the unit suite;
   - the routing check against real Xray;
   - an image build for `linux/amd64` that is started offline against the snapshot and must build, serve, and
     report this commit.
2. **`release`** runs only when the Merge gate passes on a push to `master`. It publishes that same image, not a rebuild,
   to GHCR as `ghcr.io/mureev/incy-routing:master` and `:sha-<short>`.
3. **The server** polls `:master` every two minutes.
   - A new digest is pulled, started, and checked through the reverse proxy.
   - If the check fails, the previous image is put back.
   - The tool that does this, the public path and the reverse-proxy location live in the owner's infrastructure
     repository, not here.

Other branches and pull requests get the same jobs and publish nothing.

## What the server checks

- **The profile through the proxy:** a new image is kept only if `ru-direct.json`, fetched through the reverse
  proxy, contains `"Name": "RU direct"`.
- **The container's own health:** it must report healthy, which is the image's `HEALTHCHECK` asking `/healthz`.
- **So those two answers are pinned in tests.**
  - Rename that profile, or move its file, and every deploy rolls back while the old image goes on serving.
  - `tests/test_server.py` and `tests/test_build.py` pin both.

## Data

Keep `/data` across upgrades. It holds the previous `LastUpdated` for each
profile. Losing the volume or restoring an older copy can leave the server
behind the phone. In that case the phone can skip an update. Compare the
saved and served timestamps before relying on the next refresh. An older
server clock can also leave a profile timestamp ahead of wall time.

The service reads a complete
generation through `/data/current`. An upgrade serves the existing `/data/public` files while it builds its
first validated generation, and keeps that directory available to an older image during rollback.

## Verify a deployment

Compare `build` in `/status` with the merged commit on `master`. Fetch `ru-direct.json` through the proxy
and check for `"Name": "RU direct"`. The previous image can also serve that profile, so verify both.

For routing changes, a new image can keep serving profiles from the previous generation.
Wait for a successful rebuild after rollout (`last_success` in `/status`). Check the changed rule
in the served profile and test affected and unaffected destinations with that profile in Xray
before reporting the routing change live.

### Check all profiles

Use Python 3.12+ from the release checkout. Set `BASE` to the public HTTPS prefix
and `REVISION` to the full expected commit SHA. Use the actual UTC rollout
time for `ROLLOUT` (for example `2026-12-30T12:00:00Z`).

```sh
set -eu
python3 tools/smoke.py "$BASE" "$REVISION" --environment production
echo "The service is serving a complete generation"
```

This checks liveness, revision, the server freshness flag, an independent
50-hour maximum age, the last attempt and all three
policies and file hashes. A newer service can still serve older rules.
After the scheduled refresh, repeat with
`python3 tools/smoke.py "$BASE" "$REVISION" --environment production --since "$ROLLOUT"`.
The timestamp is the start of the successful attempt. Check the [actual
routes on the device](README.md#import) separately.

The command retries a generation mismatch once. On persistent failure,
compare the build and last success, inspect logs and check the same URLs
at the origin and proxy. Keep the last working volume. Escalate unresolved
service failures to the operator with the revision and UTC times. Omit
private paths and credentials from reports.

## Rolling back

Revert the change on a new branch from current `master`. Open a pull request and wait for review,
required approvals and passing CI before merging. The server picks up the released image automatically.
Only an authorized operator may intervene on the server.
[Verify the deployment](#verify-a-deployment) after the rollback.

## Release checks

The Merge gate requires a complete run on the checked revision. Rerun **all** jobs after
a cancellation. A partial rerun cannot stand in for a complete attempt. Inspect the Security
checks summary for the compared commits, scanner versions and counts. Check the digest on
every Dockerfile stage and review Docker updates together. Run the policy tests locally with
`python3 -I -m unittest discover -s ci`. Publication verifies the tested archive and leaves the
moving tag alone when a newer commit has reached master.

### Before upgrading an existing volume

Compare all three served profiles with the expectations in
[`profiles.py`](incy_routing/profiles.py). Each required tag must occur only in
its designated list. All three profiles use `block-proxy-direct`. Blocked only
uses `AsIs` and the others use `IPIfNonMatch`. An incompatible saved profile
will return 503 immediately on upgrade. Resolve any mismatch before rollout.
After an upstream policy change check `last_error` even if `stale` is false.
A failed candidate can leave a recent successful generation online.

### A source or redirect is rejected

Use HTTPS for remote sources. Check the upstream configuration and redirect
chain against [the source policy](DECISIONS.md#13-keep-remote-dependencies-inside-the-configured-sources).
Check for circular includes or more than three nested levels. Restore the
last compatible upstream configuration or wait for a correction. Keep the
served generation intact. Verify the next successful build and all three
profile responses before closing the incident.

## HTTP and configuration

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

For a one-time import, see `python -m incy_routing.convert --help`.
Use `--strict` to stop on failed downloads. The resulting `<slug>.deeplink`
does not enable automatic updates.
