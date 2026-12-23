"""The licence: a text of others, word for word, and what we allow on top of it."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_licence_is_polyforms_word_for_word_and_ours_stands_below_it() -> None:
    """Whoever changes their text may no longer call it PolyForm. So what we allow on top has a heading of its own."""

    notice, _, rest = (ROOT / "LICENSE.md").read_text(encoding="utf-8").partition("\n\n")
    theirs, _, ours = rest.partition("\n---\n")
    assert notice.startswith("Required Notice: Copyright 2026 Opus Aether Private Limited")
    assert hashlib.sha256(" ".join(theirs.split()).encode()).hexdigest() == "835062c80137d188b19846ff67b08f697fdfa040e83bbc27220aa5bdc8482567"  # PolyForm Shield 1.0.0, without its line breaks
    assert ours.startswith("\n# Additional permission from the licensor\n") and "not from the PolyForm Project" in ours
