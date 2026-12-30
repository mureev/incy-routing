# Working on incy-routing

You are probably an AI session that has never seen this repository. Read this first; it is short.
`README.md` explains the system, and `DECISIONS.md` explains why it is the way it is.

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

Work on a branch and open a pull request. Wait for review, required approvals and passing checks
before merging. [Verify the running build and profiles](DEPLOY.md#verify-a-deployment) after rollout.
A failed health check can leave the previous version running.

## This repository is public

Nothing about the owner's server goes in here: no hostname, address or path. That lives in his private
infrastructure repository.

## Done means

- `make check` passes, with no skips.
- `make routing` passes when routing changed.
- The reason for anything non-obvious is in `DECISIONS.md`.
