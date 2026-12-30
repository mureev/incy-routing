import unittest

from images import check


class ImagePolicy(unittest.TestCase):
    def test_build_and_runtime(self):
        pin = "python:3.12-slim@sha256:" + "a" * 64
        build = f"FROM --platform=$BUILDPLATFORM {pin} AS build\n"
        check(build + "FROM " + pin)
        for other in ["python:3.12-slim", pin[:-1], pin[:-1] + "b"]:
            with self.assertRaises(ValueError):
                check(build + "from " + other)
        with self.assertRaises(ValueError):
            check(build + "FR\\\nOM python")
        with self.assertRaises(ValueError):
            check(build + "# example \\\nFROM python")
