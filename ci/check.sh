#!/usr/bin/env bash
# Run in a clean checkout of the candidate. BASE and HEAD_SHA identify the PR.
set -euo pipefail
: "${BASE:?missing base}" "${HEAD_SHA:?missing head}"
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/cache" "$tmp/report"
gitleaks=zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f
trivy=aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
semgrep=semgrep/semgrep:1.190.0@sha256:7addb2e70ff1a67e571b3b5ace219c6148b3cb0ba533008a6e1cf5d6ef164402
candidate=$(git rev-parse HEAD)
[[ "$BASE" =~ ^[a-f0-9]{40}$ && "$HEAD_SHA" =~ ^[a-f0-9]{40}$ ]]
if [[ "$HEAD_SHA" == "$candidate" ]]; then
    [[ $(git rev-parse HEAD^) == "$BASE" ]]
else
    [[ $(git show -s --format=%P HEAD) == "$BASE $HEAD_SHA" ]]
fi
echo "Comparing $BASE with $candidate, head $HEAD_SHA"
echo "$gitleaks $trivy $semgrep"
(cd "$root" && sha256sum .gitleaks.toml trivy.yaml .semgrep.yml)
docker run --rm --user "$(id -u):$(id -g)" -v "$tmp/cache:/cache" "$trivy" fs --cache-dir /cache --download-db-only
sha256sum "$tmp/cache/db/trivy.db"
run() {
    docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp --network none --cap-drop ALL --security-opt no-new-privileges \
        -v "$root:/policy:ro" -v "$tmp/report:/report" "$@"
}
git clone --quiet --bare --no-local . "$tmp/history"
git -C "$tmp/history" fetch --quiet "$PWD" "$BASE" "$HEAD_SHA"
leaks() {
    run -v "$tmp/history:/repo:ro" -v "$tree:/src:ro" -w /repo \
        -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
        "$gitleaks" "$@" --gitleaks-ignore-path /policy --ignore-gitleaks-allow --config /policy/.gitleaks.toml --redact --no-banner --exit-code 0 --report-format json
}
for side in base merge; do
    ref=$BASE
    if [[ $side == merge ]]; then ref=HEAD; fi
    tree="$tmp/$side"
    req="$tmp/packages-$side"
    mkdir "$tree" "$req"
    git archive "$ref" | tar -x -C "$tree"
    [[ -z $(find "$tree" -type l -print -quit) ]]
    [[ $(git ls-tree -r "$ref" | wc -l) -eq $(find "$tree" -type f | wc -l) ]]
    leaks dir /src --report-path "/report/$side-Gitleaks.json"
    rm -f "$tree/.semgrepignore" "$tree/.gitignore"
    touch "$tree/.semgrepignore"
    python3 -I "$root/ci/compare.py" prepare "$tree" "$req"
    run -v "$req:/packages:ro" -v "$tmp/cache:/cache" "$trivy" fs --config /policy/trivy.yaml \
        --cache-dir /cache --skip-db-update --offline-scan --list-all-pkgs --format json \
        --output "/report/$side-Trivy.json" /packages
    mkdir "$tmp/production-$side"
    python3 -I "$root/ci/xray.py" "$tree" "$tmp/production-$side"
    run -v "$tmp/production-$side:/production:ro" -v "$tmp/cache:/cache" "$trivy" rootfs --config /policy/trivy.yaml \
        --cache-dir /cache --skip-db-update --offline-scan --list-all-pkgs --format json \
        --output "/report/$side-Xray.json" /production
    run -v "$tree:/src:ro" -w /src --entrypoint semgrep "$semgrep" scan --metrics=off --disable-version-check \
        --disable-nosem --no-git-ignore --config /policy/.semgrep.yml --strict --json-output="/report/$side-Semgrep.json" --quiet . >/dev/null
done
leaks git /repo --log-opts="$BASE..$HEAD_SHA" --report-path /report/history.json
python3 -I "$root/ci/compare.py" compare "$tmp/report"
