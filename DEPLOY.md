# Delivery

Merge a reviewed pull request into `master` after the required checks pass.
CI publishes the image. The server independently decides whether to keep it.

## What a push does

1. **CI** (`.github/workflows/ci.yml`) runs three jobs:
   - lint and the unit suite;
   - the routing check against real Xray;
   - an image build for `linux/amd64` that is started offline against the snapshot and must build, serve, and
     report this commit.
2. **`release`** runs only when all three pass on a push to `master`. It publishes that same image, not a rebuild,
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

`/data` is a volume, so `LastUpdated` survives a new image and phones don't re-download geo files after a deploy.
Losing it costs one rebuild at start-up and one geo download per phone. The service reads a complete
generation through `/data/current`. An upgrade serves the existing `/data/public` files while it builds its
first validated generation, and keeps that directory available to an older image during rollback.

## Verify a deployment

Compare `build` in `/status` with the merged commit on `master`. Fetch `ru-direct.json` through the proxy
and check for `"Name": "RU direct"`. The previous image can also serve that profile, so verify both.

For routing changes, a new image can keep serving profiles from the previous generation.
Wait for a successful rebuild after rollout (`last_success` in `/status`). Check the changed rule
in the served profile and test affected and unaffected destinations with that profile in Xray
before reporting the routing change live.

## Rolling back

Revert the change on a new branch from current `master`. Open a pull request and wait for review,
required approvals and passing CI before merging. The server picks up the released image automatically.
Only an authorized operator may intervene on the server.
[Verify the deployment](#verify-a-deployment) after the rollback.
