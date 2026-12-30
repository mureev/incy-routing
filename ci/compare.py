"""Check scanner coverage and compare findings without printing source or secrets."""

import json
import re
import sys
from collections import Counter
from pathlib import Path


def packages(tree):
    # Include every platform in the universal lock, even on a Linux runner.
    pins = set()
    for line in (tree / "requirements-dev.lock").read_text().splitlines():
        spec = line.strip()
        if not spec or spec.startswith(("#", "--hash=sha256:")):
            continue
        pin = spec.split(";")[0].rstrip(" \\")
        if not re.fullmatch(r"[\w.-]+==[\w.+-]+", pin):
            raise ValueError("unrecognized dependency")
        pins.add(pin.lower())
    if not pins:
        raise ValueError("empty lock")
    return pins


def prepare(tree, destination):
    (destination / "requirements.txt").write_text("\n".join(sorted(packages(tree))) + "\n")


def inventory(report, tree):
    (target,) = report["Results"]
    scanned = {p["Name"].lower() + "==" + p["Version"] for p in target["Packages"]}
    if Path(target["Target"]).name != "requirements.txt" or scanned != packages(tree):
        raise ValueError("incomplete dependency scan")
    findings = Counter(
        (item["PkgName"], item["VulnerabilityID"], item["Severity"])
        for item in target.get("Vulnerabilities", [])
        if item["Severity"] in ("HIGH", "CRITICAL")
    )
    return findings, len(scanned)


def code(report, tree):
    required = {str(f.relative_to(tree)) for f in tree.rglob("*.py") if f.stat().st_size}
    required.update(
        str(f.relative_to(tree))
        for f in (tree / ".github").rglob("*")
        if f.suffix in {".yaml", ".yml"} and f.is_file()
    )
    scanned = {p.removeprefix("/src/").removeprefix("./") for p in report["paths"]["scanned"]}
    if report["errors"] or not required or not required <= scanned:
        raise ValueError("incomplete source scan")
    # Community builds can redact extra.lines to a constant. Compare the matched bytes.
    findings = Counter()
    for item in report["results"]:
        path = item["path"].removeprefix("/src/").removeprefix("./")
        if path not in required or item["extra"]["severity"] != "ERROR":
            raise ValueError("unexpected source finding")
        data = (tree / path).read_bytes()
        start, end = item["start"]["offset"], item["end"]["offset"]
        if not 0 <= start < end <= len(data):
            raise ValueError("invalid match range")
        findings[item["check_id"], path, data[start:end]] += 1
    return findings, len(scanned)


def secrets(report, _tree=None):
    if not isinstance(report, list):
        raise ValueError("invalid secret report")
    return Counter((item["RuleID"], item["File"]) for item in report), "tree"


def modules(report, _tree):
    (target,) = report["Results"]
    names = {package["Name"] for package in target["Packages"]}
    if target["Type"] != "gobinary" or "github.com/xtls/xray-core" not in names or len(names) < 2:
        raise ValueError("Incomplete Xray scan")
    findings = Counter(
        (item["PkgName"], item["VulnerabilityID"], item["Severity"])
        for item in target.get("Vulnerabilities", [])
        if item["Severity"] in ("HIGH", "CRITICAL")
    )
    return findings, len(names)


def compare(directory):
    added = 0
    for name, parse in (("Gitleaks", secrets), ("Trivy", inventory), ("Xray", modules), ("Semgrep", code)):
        old, new = (
            parse(json.loads((directory / f"{side}-{name}.json").read_text()), directory.parent / side)
            for side in ("base", "merge")
        )
        delta = sum((new[0] - old[0]).values())
        print(f"- {name} existing {sum(old[0].values())}, introduced {delta}, scanned {old[1]} → {new[1]}")
        added += delta
    history, _ = secrets(json.loads((directory / "history.json").read_text()))
    print(f"- Gitleaks history matches {sum(history.values())}")
    return added + sum(history.values())


if __name__ == "__main__":
    try:
        if sys.argv[1] == "prepare":
            prepare(Path(sys.argv[2]), Path(sys.argv[3]))
        elif sys.argv[1] == "compare":
            sys.exit(1 if compare(Path(sys.argv[2])) else 0)
        else:
            sys.exit("Unknown scanner command")
    except (KeyError, TypeError, ValueError, OSError):
        sys.exit("Incomplete scanner input or report")
