"""How we treat each other: the page is there, people can find it, and it says where to write."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_page_says_where_to_write_and_where_it_comes_from() -> None:
    page = (ROOT / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8")
    assert "hello@afterlight.engineering" in page
    assert "Contributor Covenant" in page and "creativecommons.org/licenses/by/4.0" in page


def test_it_is_found_from_the_readme_contributing_and_the_issue_chooser() -> None:
    for one in ("README.md", "CONTRIBUTING.md"):
        assert "(CODE_OF_CONDUCT.md)" in (ROOT / one).read_text(encoding="utf-8"), one
    assert "CODE_OF_CONDUCT.md#if-something-happens" in (ROOT / ".github" / "ISSUE_TEMPLATE" / "config.yml").read_text(
        encoding="utf-8"
    )
