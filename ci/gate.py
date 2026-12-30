"""Check the exact attempt and the actual checkout (a merge commit for PRs)."""

import json
import os
import sys

REQUIRED = {
    "test": "lint + unit",
    "routing": "routing (real Xray)",
    "image": "image builds and serves",
    "security": "Security checks",
}


def verify(report, needs, sha, attempt):
    jobs = {job["name"]: job for job in report["jobs"]}
    if len(jobs) != len(report["jobs"]) or len(jobs) != report["total_count"]:
        raise ValueError("Duplicate or incomplete job list")
    if jobs.keys() - {"Merge gate", "publish image", "upstream unchanged"} != set(REQUIRED.values()):
        raise ValueError("Unexpected job set for this attempt. Rerun all jobs.")
    if needs.keys() != REQUIRED.keys():
        raise ValueError("Check workflow dependencies against the required jobs")
    for key, name in REQUIRED.items():
        job = jobs[name]
        # GitHub assigns copied jobs the new attempt number on partial reruns.
        if job["run_attempt"] != attempt or needs[key]["outputs"].get("attempt") != str(attempt):
            raise ValueError("Unexpected attempt")
        if (job["status"], job["conclusion"]) != ("completed", "success") or needs[key]["result"] != "success":
            raise ValueError(f"{name} did not succeed")
        if needs[key]["outputs"].get("revision") != sha:
            raise ValueError(f"{name} did not check {sha}")


if __name__ == "__main__":
    verify(
        json.load(sys.stdin),
        json.loads(os.environ["NEEDS"]),
        os.environ["GITHUB_SHA"],
        int(os.environ["GITHUB_RUN_ATTEMPT"]),
    )
    print(f"Verified {len(REQUIRED)} jobs for {os.environ['GITHUB_SHA']}")
