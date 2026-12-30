# Working on incy-routing

Start with [the profiles and setup](README.md), [routing decisions](DECISIONS.md)
and [release checks](DEPLOY.md). The service uses Python 3.12+ and the standard
library. Xray checks generated rules. Keep private deployment details out of Git.

## Check a change

From the repository root, in a clean virtual environment:

```sh
set -eu
python -m pip install --require-hashes --no-deps -r requirements-dev.lock
make check
python -I -m unittest discover -s ci
echo "Local checks passed"
```

- `make routing` needs Linux x86-64 and network access for pinned downloads.
  It tests both Xray versions. A pass cannot verify INCY on a phone.
- `make canary` uses current upstream data. Keep it separate from the snapshot.
- `make image` builds locally. `make run` starts the service with state in
  `./data`. Check the profile itself after startup.
- Keep the review date in the first README comment current when behavior changes.

## Who decides what

Within the agreed task, add required development tools from existing sources, update
their locks and run checks in the existing CI without asking again. This includes
verification steps in `.github/`. Review the scripts they call too. Ask before changing
permissions, secrets, trusted sources, workflow triggers, delivery or repository settings.
Ask before other changes under `.github/`. Keep required checks in force.

Also ask before you:

- add a runtime dependency, or a fetch from any new third party;
- rename a profile or move its file. Phones and the server's health check depend on both (`DEPLOY.md`);
- move the pins in `tools/routing_check.sh` without updating the routing cases that depend on them.

## `master` is production

Work on a branch. If authorized, open a pull request and squash through
the GitHub API after review, required approvals and a passing Merge gate
on the current base. Verify the head SHA before merging. Otherwise hand
the owner the branch, target and check results. [Verify the running build and profiles](DEPLOY.md#verify-a-deployment) after rollout.
A failed health check can leave the previous version running.

## This repository is public

Nothing about the owner's server goes in here: no hostname, address or path. That lives in his private
infrastructure repository.

## Done means

- `make check` passes, with no skips.
- `make routing` passes when routing changed.
- The reason for anything non-obvious is in `DECISIONS.md`.
