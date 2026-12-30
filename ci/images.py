"""Require a digest on each external stage of the production Dockerfile."""

import re
from pathlib import Path


def check(text):
    stages = []
    if re.search(r"(?im)^\s*#\s*escape\s*=", text):
        raise ValueError("Use the default Dockerfile escape")
    text = re.sub(r"(?m)^[ \t]*(?:#.*)?\n", "", text)
    for line in re.sub(r"\\[ \t]*\r?\n", "", text).splitlines():
        if not re.match(r"\s*FROM\b", line, re.IGNORECASE):
            continue
        match = re.fullmatch(
            r"\s*FROM\s+(?:--platform=\$BUILDPLATFORM\s+)?"
            r"([\w./:-]+)@(sha256:[0-9a-f]{64})(?:\s+AS\s+[\w-]+)?\s*",
            line,
            re.IGNORECASE,
        )
        if not match:
            raise ValueError("Pin every FROM to its multi-platform manifest digest")
        stages.append(match.groups())
    if not stages or len(dict(stages)) != len(set(stages)):
        raise ValueError("Missing or inconsistent base image digests")


if __name__ == "__main__":
    check(Path("Dockerfile").read_text())
