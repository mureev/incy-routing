"""Small scanner fixtures. Run from the repository with unittest discover -s ci."""

import json
import tempfile
import unittest
from pathlib import Path

from compare import compare, prepare


class Comparison(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.reports = Path(temp.name) / "reports"
        self.reports.mkdir()
        self.target = {"Target": "requirements.txt", "Packages": [{"Name": "demo", "Version": "1"}]}
        for side in ("base", "merge"):
            tree = self.reports.parent / side
            tree.mkdir()
            (tree / "example.py").write_text("pass")
            (tree / "requirements-dev.lock").write_text("demo==1 ; sys_platform == 'win32'\n")
            prepare(tree, tree)
            self.assertEqual((tree / "requirements.txt").read_text(), "demo==1\n")
            modules = [{"Name": "github.com/xtls/xray-core"}, {"Name": "stdlib"}]
            self.write(side + "-Xray", {"Results": [{"Type": "gobinary", "Packages": modules}]})
            self.write(side + "-Gitleaks", [])
            self.write(side + "-Trivy", {"Results": [self.target]})
            self.write(side + "-Semgrep", {"errors": [], "results": [], "paths": {"scanned": ["example.py"]}})
        self.write("history", [])

    def write(self, name, data):
        (self.reports / f"{name}.json").write_text(json.dumps(data))

    def test_compare(self):
        self.assertEqual(compare(self.reports), 0)
        self.target["Vulnerabilities"] = [{"PkgName": "demo", "Severity": "HIGH", "VulnerabilityID": "example"}]
        self.write("merge-Trivy", {"Results": [self.target]})
        self.assertEqual(compare(self.reports), 1)
        self.write("base-Trivy", {"Results": [self.target]})
        self.assertEqual(compare(self.reports), 0)
        self.write("history", [{"RuleID": "rule", "File": "example.py"}])
        self.assertEqual(compare(self.reports), 1)

    def test_different_match_same_rule(self):
        item = {
            "check_id": "rule",
            "path": "example.py",
            "extra": {"severity": "ERROR"},
            "start": {"offset": 0},
            "end": {"offset": 4},
        }
        for side in ("base", "merge"):
            self.write(side + "-Semgrep", {"errors": [], "results": [item], "paths": {"scanned": ["example.py"]}})
        (self.reports.parent / "merge" / "example.py").write_text("exit")
        self.assertEqual(compare(self.reports), 1)

    def test_missing_coverage(self):
        self.write("merge-Semgrep", {"errors": [], "results": [], "paths": {"scanned": []}})
        with self.assertRaisesRegex(ValueError, "source scan"):
            compare(self.reports)
        self.target["Packages"] = []
        self.write("merge-Trivy", {"Results": [self.target]})
        with self.assertRaisesRegex(ValueError, "dependency scan"):
            compare(self.reports)

    def test_missing_binary_coverage(self):
        self.write("merge-Xray", {"Results": []})
        with self.assertRaises(ValueError):
            compare(self.reports)
