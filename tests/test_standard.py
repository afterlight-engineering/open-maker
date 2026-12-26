"""Rules for the whole code that a tool can hold, so that nobody has to remember them. The words for them stand in AGENTS.md."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "open_maker"
IN_THE_BOX = ("box/", "box_reading/")  # these run in the locked box, and can't use the rest of Open Maker

# Who may do something by itself, and why. A list may only get shorter. If yours is missing here, use what the message names.
OWN = {
    "json.loads": {
        "words.py": "this is the one way",
        "ai/bridge.py": "runs by itself, and only looks for a number",
        "ai/models.py": "lines of the person's own AI, and an answer that nobody expected is no list",
        "ai/programs.py": "lines of the person's own AI",
        "connect.py": "settings of other programs, which have to stay as they are, letter by letter",
        "engine/box_linux.py": "an order from Open Maker to itself",
        "filaments/shelf.py": "a file of ours",
        "folder_for_ai.py": "the answer of a window of ours",
        "mcp_server.py": "between two parts of Open Maker, and lines of the person's own agent",
        "plugins.py": "a file of ours",
        "settings.py": "a file of ours, and a damaged one is noticed there",
        "themes.py": "is stricter: it also refuses a name that stands there twice",
    },
    "shutil.which": {"ai/programs.py": "this is the one way", "ask_linux.py": "the same as server.py", "server.py": "only in the folders of the system, which it names in full"},
    "mimetypes.guess_type": {"ai/known.py": "for a logo of ours, whose ending every system knows"},
}
INSTEAD = {
    "json.loads": "Use understood() of words.py: the text may be from anybody.",
    "shutil.which": "Use find() of ai/programs.py: Windows looks first where Open Maker was started.",
    "mimetypes.guess_type": "Say the kind yourself, as KINDS in server.py does: on Windows another program may have changed what this says.",
}


def code() -> Iterator[tuple[str, ast.Module]]:
    for file in sorted(ROOT.rglob("*.py")):
        name = file.relative_to(ROOT).as_posix()
        if not name.startswith(IN_THE_BOX):
            yield name, ast.parse(file.read_text(encoding="utf-8"))


@pytest.mark.parametrize("call", OWN)
def test_there_is_one_way_to_do_it(call: str) -> None:
    found = {name for name, tree in code() for node in ast.walk(tree) if isinstance(node, ast.Attribute) and ast.unparse(node) == call}
    assert found <= set(OWN[call]), INSTEAD[call]
    assert found == set(OWN[call]), "Somebody has mended one. Take it out of the list, so that it stays like that."


def test_no_command_goes_through_a_shell() -> None:
    assert not [name for name, tree in code() for node in ast.walk(tree) if isinstance(node, ast.keyword) and node.arg == "shell" and ast.unparse(node.value) != "False"]
