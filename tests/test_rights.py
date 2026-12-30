"""Whoever sends a pull request ticks a box to agree to "Your rights and ours", and the check finds the box where people tick it."""

from __future__ import annotations

from pathlib import Path

import pytest
import rights

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
BOX = "- [ ] It is mine to give"


def test_the_template_has_the_box_once_and_it_counts_only_when_ticked() -> None:
    assert TEMPLATE.count(BOX) == 1
    assert not rights.given(TEMPLATE)
    assert rights.given(TEMPLATE.replace(BOX, "- [x] It is mine to give"))
    assert rights.given(TEMPLATE.replace(BOX, "- [X] It is mine to give"))


@pytest.mark.parametrize(
    ("text", "agrees"),
    [
        ("", False),
        ("It is mine to give.", False),  # words without a box are not a tick
        ("Closes #106\n\n## What changed\n\n- Duplicate opens the copy.", False),
        (rights.LINE, True),  # what the check asks people to paste
        ("Disclosure\r\n\r\n  * [x] It is mine to give, on the terms in CONTRIBUTING.md.\r\n", True),
    ],
)
def test_the_tick_is_found(text: str, agrees: bool) -> None:
    assert rights.given(text) is agrees


def test_without_a_tick_it_says_what_to_do(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("PULL_REQUEST", "Closes #106")
    assert rights.main() == 1
    assert rights.LINE in capsys.readouterr().out
    monkeypatch.setenv("PULL_REQUEST", rights.LINE)
    assert rights.main() == 0


def test_github_asks_again_when_the_text_changes_and_leaves_programs_alone() -> None:
    workflow = (ROOT / ".github" / "workflows" / "rights.yml").read_text(encoding="utf-8")
    assert "types: [opened, edited, reopened, synchronize]" in workflow
    assert "github.event.pull_request.user.type != 'Bot'" in workflow
    assert "PULL_REQUEST: ${{ github.event.pull_request.body }}" in workflow
    assert '{ "context": "Your rights and ours", "integration_id": 15368 }' in (ROOT / "tools" / "protect-main.sh").read_text(
        encoding="utf-8"
    )
