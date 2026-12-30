"""Whether the person who sends a pull request agrees to "Your rights and ours" in CONTRIBUTING.md:

    PULL_REQUEST="the text of the pull request" python3 tools/rights.py

They agree by ticking the last box of the pull request's template. GitHub asks this with every pull request, and again whenever its
text changes (.github/workflows/rights.yml). Until the box is ticked, this says what to do and ends with 1.
"""

from __future__ import annotations

import os
import re

TICKED = re.compile(r"^\s*[-*] \[[xX]\] It is mine to give\b", re.MULTILINE)
LINE = "- [x] It is mine to give, on the terms in [CONTRIBUTING.md](https://github.com/afterlight-engineering/open-maker/blob/main/CONTRIBUTING.md#your-rights-and-ours)."


def given(text: str) -> bool:
    return bool(TICKED.search(text))


def main() -> int:
    if given(os.environ.get("PULL_REQUEST", "")):
        print("The box is ticked. Thank you!")
        return 0
    print(
        "::error::Please tick the box “It is mine to give” in the text of this pull request. If the text has no such box, add this line:"
        f"\n\n{LINE}\n\n"
        "It says that you agree to “Your rights and ours” in CONTRIBUTING.md. This check runs again by itself once you save the text."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
