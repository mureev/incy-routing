"""The review date stays machine-readable without preceding the title on GitHub."""

from datetime import UTC, datetime, timedelta
from pathlib import Path


def test_readme_review_date():
    text = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    first = text.splitlines()[0]
    assert text.count("last_reviewed:") == 1
    reviewed = datetime.strptime(first, "<!-- last_reviewed: %Y-%m-%d -->").date()
    assert first == f"<!-- last_reviewed: {reviewed.isoformat()} -->"
    today = datetime.now(UTC).date()
    assert today - timedelta(days=180) <= reviewed <= today
