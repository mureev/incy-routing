import unittest

from gate import REQUIRED, verify


class GateTest(unittest.TestCase):
    def setUp(self):
        self.jobs = [{"name": name, "status": "completed", "conclusion": "success"} for name in REQUIRED.values()]
        for job in self.jobs:
            job["run_attempt"] = 2
        self.needs = {
            key: {"result": "success", "outputs": {"revision": "merge", "attempt": "2"}}
            for key in REQUIRED
        }

    def check(self, count=None):
        verify({"jobs": self.jobs, "total_count": len(self.jobs) if count is None else count}, self.needs, "merge", 2)

    def test_complete_attempt_with_optional_jobs(self):
        self.jobs.extend([{"name": "publish image"}, {"name": "upstream unchanged"}, {"name": "Merge gate"}])
        self.check()

    def test_skip_cancel_failure(self):
        for job in self.jobs:
            for outcome in ("skipped", "cancelled", "failure"):
                job["conclusion"] = outcome
                with self.assertRaisesRegex(ValueError, "did not succeed"):
                    self.check()
            job["conclusion"] = "success"

    def test_wrong_checkout(self):
        self.needs["security"]["outputs"]["revision"] = "head"
        with self.assertRaisesRegex(ValueError, "did not check"):
            self.check()

    def test_duplicate(self):
        self.jobs.append(self.jobs[0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.check()

    def test_truncated(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.check(len(self.jobs) + 1)

    def test_partial_rerun(self):
        self.jobs.pop()
        with self.assertRaisesRegex(ValueError, "Rerun all"):
            self.check()

    def test_previous_attempt(self):
        self.jobs[0]["run_attempt"] = 1
        with self.assertRaisesRegex(ValueError, "attempt"):
            self.check()

    def test_copied_success_has_new_api_attempt_but_old_output(self):
        self.needs["security"]["outputs"]["attempt"] = "1"
        with self.assertRaisesRegex(ValueError, "Unexpected attempt"):
            self.check()
