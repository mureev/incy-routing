import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xray import fetch, release


class ValidatorPin(unittest.TestCase):
    def source(self, pin):
        return f'XTLS/Xray-core/releases/download/v1.2.3/\n    "amd64": ("Xray-linux-64.zip", "{pin}"),\n'

    def test_digest_formats(self):
        digest = "a" * 64
        for pin in (digest, "sha256:" + digest):
            self.assertEqual(release(self.source(pin)), ("v1.2.3", digest))
        for pin in ("sha512:" + digest, digest[:-1], digest + "a"):
            with self.assertRaises(ValueError):
                release(self.source(pin))
        with self.assertRaises(ValueError):
            release(self.source(digest) + self.source(digest).splitlines()[1])

    def test_commented_duplicate(self):
        second = self.source("b" * 64).splitlines()[1] + "  # other archive"
        with self.assertRaisesRegex(ValueError, "one amd64"):
            release(self.source("a" * 64) + second)

    def test_archive_must_match_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "Dockerfile").write_text(self.source("sha256:" + "a" * 64))
            mock = patch("urllib.request.urlopen", return_value=io.BytesIO(b"wrong archive"))
            with mock, self.assertRaisesRegex(ValueError, "Unexpected Xray"):
                fetch(tree, tree)
            self.assertFalse((tree / "xray").exists())
