"""Inspect the production amd64 dependency without executing candidate code."""

import hashlib
import io
import re
import sys
import urllib.request
import zipfile
from pathlib import Path


def fetch(tree, destination):
    dockerfile = (tree / "Dockerfile").read_text()
    (version,) = re.findall(r"XTLS/Xray-core/releases/download/(v[0-9.]+)/", dockerfile)
    (digest,) = re.findall(r'"amd64": \("Xray-linux-64.zip", "([a-f0-9]{64})"\)', dockerfile)
    url = f"https://github.com/XTLS/Xray-core/releases/download/{version}/Xray-linux-64.zip"
    with urllib.request.urlopen(url, timeout=120) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != digest:
        raise ValueError("Unexpected Xray release digest")
    with zipfile.ZipFile(io.BytesIO(archive)) as release:
        (destination / "xray").write_bytes(release.read("xray"))
    (destination / "xray").chmod(0o755)  # Trivy only inspects executable Go binaries.


if __name__ == "__main__":
    fetch(Path(sys.argv[1]), Path(sys.argv[2]))
