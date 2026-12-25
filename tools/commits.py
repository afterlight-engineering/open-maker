"""Look at commits before they become part of Open Maker for good:

    python3 tools/commits.py origin/main      what your branch adds to it
    python3 tools/commits.py --all            every text there is, for our name alone

GitHub does the first with every pull request, and looks at the title and the text of it, too (`PULL_REQUEST`): they become the one
commit on `main`. It looks for two things that are hard to take back later: an AI as an author, and our name cut short. Keys and passwords are looked for by another program, in `.github/workflows/ci.yml`.

It needs Python and git, and nothing else.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Iterator

# Programs and addresses, and no first names: there are people who are called Claude or Devin.
AN_AI = re.compile(
    r"@(?:[\w-]+\.)*(?:anthropic\.com|openai\.com|cursor\.(?:com|sh)|aider\.chat|ampcode\.com|opencode\.ai|devin\.ai|cognition\.(?:ai|com)|windsurf\.com|all-hands\.dev)\b"
    r"|\bclaude(?:[ -]?(?:code|ai|opus|sonnet|haiku|fable|\d)|\[bot\]|\s*$)"
    r"|\b(?:chatgpt|gpt-?\d|codex|copilot|cursor ?agent|gemini[ -](?:cli|code|pro|flash|\d)|google-labs-jules|devin-ai|aider|windsurf|opencode|openhands)\b",
    re.IGNORECASE,
)
AUTHOR_LINE = re.compile(r"\s*(?:co-authored|co-developed|generated|written)-by\s*:(.*)", re.IGNORECASE)
# "Generated with ..." at the beginning of a line, where some programs put it by themselves. There a first name is enough.
MADE_WITH = re.compile(r"\W*(?:generated|created|made|written) (?:with|by|using)\b(.*)", re.IGNORECASE)
A_NAME = re.compile(r"\b(?:claude|gemini|cursor|devin|jules|goose|hermes|amp|an ai)\b", re.IGNORECASE)

# "Afterlight" alone. What belongs to an address, to a header or to the name of a file is left in peace.
ALONE = re.compile(r"(?<![\w@/.-])Afterlight(?![\w-]|\.\w)(?!(?:\s|&nbsp;|[*_#/>])+(?:Engineering|Studio)\b)")
TEXTS = (".css", ".html", ".json", ".md", ".py", ".sh", ".toml", ".ts", ".tsx", ".yaml", ".yml")
# Written by programs, or by a lawyer, or only read by us. And this file, which has to write it.
NOT_THESE = re.compile(r"(?:tests|open_maker/page)/|(?:.*/)?(?:LICENSE|package-lock\.json|[^/]+\.test\.tsx?)\Z|tools/commits\.py\Z")


def main(given: list[str]) -> int:
    if given == ["--all"]:
        found = [line for path in git("ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0") for line in cut_short("HEAD", path)]
    elif len(given) in (1, 2) and not any(one.startswith("-") for one in given):
        before, after = given[0], given[1] if len(given) == 2 else "HEAD"
        found = [*messages(before, after), *written("The pull request", os.environ.get("PULL_REQUEST", "")), *texts(before, after)]
    else:
        print(__doc__)
        return 2
    print("\n".join(found) or "Nothing found.")
    return bool(found)


def messages(before: str, after: str) -> Iterator[str]:
    """Who made each commit, and what is written about it."""

    for commit in git("log", "--format=%h%x00%an <%ae>%x00%cn <%ce>%x00%B%x01", f"{before}..{after}").split("\x01"):
        if not commit.strip():
            continue
        name, author, committer, text = commit.strip("\n").split("\0")
        about = f"Commit {name}"
        for who in sorted({author, committer}):
            if AN_AI.search(who):
                yield f"{about}: made by “{who}”. The author is the person who answers for it."
        yield from written(about, text)


def written(about: str, text: str) -> Iterator[str]:
    for line in text.splitlines():
        by, made = AUTHOR_LINE.match(line), MADE_WITH.match(line)
        if (by and AN_AI.search(by[1])) or (made and (AN_AI.search(made[1]) or A_NAME.search(made[1]))):
            yield f"{about}: “{line.strip()}”. Leave this line out: the author is the person who answers for it. That an AI helped, say in words of your own in the pull request."
    if ALONE.search(text):
        yield f"{about}: “Afterlight” stands alone in its message. Write “Afterlight Engineering” or “Afterlight Studio”."


def texts(before: str, after: str) -> Iterator[str]:
    """Only the lines that are new: what was there before is no fault of this change."""

    for path in git("diff", "--name-only", "--no-renames", "--diff-filter=AM", "-z", f"{before}...{after}").split("\0"):
        if is_text(path):
            added = git("diff", "--unified=0", "--no-renames", "--no-color", "--no-ext-diff", f"{before}...{after}", "--", f":(literal){path}")
            new = {line for at, many in re.findall(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", added, re.MULTILINE) for line in range(int(at), int(at) + int(many or 1))}
            yield from cut_short(after, path, new)


def cut_short(commit: str, path: str, only: set[int] | None = None) -> Iterator[str]:
    if not is_text(path):
        return
    text = git("show", f"{commit}:{path}")
    for one in ALONE.finditer(text):
        line = text.count("\n", 0, one.start()) + 1
        if only is None or line in only:
            yield f"{path}, line {line}: “Afterlight” stands alone. Write “Afterlight Engineering” or “Afterlight Studio”."


def is_text(path: str) -> bool:
    return (path.endswith(TEXTS) or path == "start") and not NOT_THESE.match(path)


def git(*words: str) -> str:
    return subprocess.run(["git", *words], check=True, capture_output=True).stdout.decode("utf-8", "replace")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
