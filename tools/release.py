"""Make a release of everything, ready to be published:

    uv run python tools/release.py 0.2.0 --number
    uv run python tools/release.py 0.2.0 --run 51637504299 --tried 4524aa74… --tried-linux 12a18e2d… --what "Corners can be rounded" --what "Starts twice as fast"

`main` on GitHub takes only pull requests. So the first line comes before one: it writes the number into the code, and what is new
goes into CHANGELOG.md by hand. The second is for `main` as GitHub has it then, and changes nothing in it any more.

The installer for Windows and the package for Linux can't be made on a Mac. GitHub makes both for each pull request
(`.github/workflows/windows-installer.yml` and `linux-installer.yml`). `--run` names that run. `--tried` is the SHA-256 of the installer for
Windows that somebody has installed on a real computer, and `--tried-linux` that of the package for Linux. `ci` instead of a checksum takes the
file that GitHub's own test installed, started and removed in that run: it notes the checksum before, and compares it after. They are fetched from there, and
nothing else is taken: not another run, not one of somebody else's copy of Open Maker, and not another file than the one that was tried.
A release without one of them has to be asked for with `--without-linux` or `--only-mac`, because its download leads nowhere then.

One version number for Open Maker and its app, which `desktop/release.sh` makes when it is there. The app carries the signed
release inside, so the list is signed twice: without the app for what is in it, and then with it for everybody. The files end up
in `dist/0.2.0`. Nothing is published: the last lines say how that is done, and fit what is on GitHub at that moment. To read them again: `uv run python tools/release.py 0.2.0 --lines`

What GitHub has tested already isn't tested again: checked() says when that is certain.

The list of versions is signed, so that nobody else can hand out an update. The key is made once, by whoever answers for
the releases, and stays with them. Its passphrase is asked for once, at the beginning:

    ssh-keygen -t ed25519 -f ~/.ssh/open-maker-release -C open-maker-release

Its public half stands in `install.sh`, at `signed_by`. The first release puts it there. No other one can change it.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "afterlight-engineering/open-maker"
PRIVATE = f"{REPO}-private"  # where everybody works on it. The public one gets only what is released
ROOT = Path(__file__).resolve().parents[1]
NUMBER = Path("open_maker/__init__.py")  # the one place where the number of the version stands
VERSION = re.compile(r"\d+\.\d+\.\d+\Z")
USED_UP = ("1.0.0", "1.0.1")  # npm had them in December 2026, when its package still had numbers of its own. It never gives one twice
MAC, WINDOWS, LINUX = "Open-Maker.dmg", "Open-Maker.exe", "Open-Maker.deb"  # the apps under names that never change. The buttons in the README lead there
PACKAGE, PACKED = "desktop/package.json", "desktop/electron-builder.yml"
WINDOW, WINDOW_WITH = ("desktop/src", "desktop/resources", PACKED, "desktop/signed.yml"), ("electron", "electron-builder", "esbuild")  # what the window is made of, and with
CALLED = {MAC: "Open-Maker-{}-mac-arm64.dmg", WINDOWS: "Open-Maker-{}-windows-x64.exe", LINUX: "Open-Maker-{}-linux-amd64.deb"}  # and what each is called in a release
BY_GITHUB = {WINDOWS: ("windows", "installer for Windows"), LINUX: ("linux", "package for Linux")}  # under which name it lies in the run, and what it is
NOTED = "tested.sha256"  # the checksum that the test of an app noted before it tried it
SIGNED_BY = re.compile(r"^  signed_by='(.*)'$", re.MULTILINE)


# What GitHub has as `main`, the pull request that it came from, and what its own checks said of that. No other app counts: 15368 is GitHub Actions.
MAIN = """query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) { ref(qualifiedName: "refs/heads/main") { target { ... on Commit { oid
  associatedPullRequests(first: 5) { nodes { mergeCommit { oid } commits(last: 1) { nodes { commit { tree { oid }
    checkSuites(first: 20, filterBy: {appId: 15368}) { nodes { checkRuns(first: 50, filterBy: {checkType: LATEST}) { nodes { name conclusion } } } }
  } } } } } } } } } }"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Make a release, ready to be published.")
    parser.add_argument("version", nargs="?", help="its number, like 0.2.0")
    parser.add_argument("--what", action="append", help="something new, in one plain sentence; may be given several times")
    parser.add_argument("--number", action="store_true", help="only write the number into the code, for the pull request")
    parser.add_argument("--run", "--windows", metavar="RUN", help="the number of the run on GitHub that made the apps for Windows and Linux, for the last commit of the pull request")
    parser.add_argument("--tried", metavar="SHA256", help="the checksum of the installer for Windows that somebody tried on a real computer, or ci for the one that GitHub's test installed")
    parser.add_argument("--tried-linux", metavar="SHA256", help="the checksum of the package for Linux that somebody tried on a real computer, or ci for the one that GitHub's test installed")
    parser.add_argument("--approval-helper", type=Path, help="a program that asks somebody to approve exactly this build, and then gives the passphrase to ssh-add")
    parser.add_argument("--leave-installers", action="store_true", help="with --approval-helper: fetch only the checksums of the two apps, and leave the apps at GitHub. Then installers.yml has to put them into the release")
    parser.add_argument("--without-linux", action="store_true", help="with Windows and without Linux. Its download leads nowhere then")
    parser.add_argument("--only-mac", action="store_true", help="without Windows and Linux. The button in the README leads nowhere then")
    parser.add_argument("--code", type=Path, metavar="FOLDER", help="what GitHub makes the two of: the code and a list that nobody has signed, into this folder")
    parser.add_argument("--window", action="store_true", help="only look whether the window around Open Maker changed since the last version, and whether its number went up then")
    parser.add_argument("--lines", action="store_true", help="only say once more how a version that was made is published")
    parser.add_argument("--key", type=Path, default=Path.home() / ".ssh" / "open-maker-release", help="the key that signs the list of versions")
    given = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # its own words stay in order with those of the programs that it starts
    if given.code:
        version = re.search(r'__version__ = "([^"]*)"', (ROOT / NUMBER).read_text(encoding="utf-8"))[1]  # type: ignore[index]
        # GitHub makes the two on different computers. The time of the commit gives both the same number.
        return pack(ROOT, version, [], None, given.code.resolve(), time.gmtime(int(run("git", "show", "--no-patch", "--format=%ct", "HEAD"))))
    if given.window:
        return window_has_its_number(ROOT)
    if not VERSION.match(given.version or ""):
        raise SystemExit("The number of a release has three parts, like 0.2.0.")
    out = ROOT / "dist" / given.version
    if not (given.number or given.lines) and given.only_mac == bool(given.run):
        raise SystemExit("Say which installer for Windows goes along, with --run and --tried. Or say --only-mac: then the button for Windows leads nowhere.")
    if given.run and given.without_linux == bool(given.tried_linux):
        raise SystemExit("Say which package for Linux goes along, with --tried-linux. Or say --without-linux: then its download leads nowhere.")
    if given.leave_installers and not given.approval_helper:
        raise SystemExit("--leave-installers goes with --approval-helper. Otherwise the apps for Windows and Linux would be missing in what is published by hand.")
    if given.number:
        notes(ROOT, given.version)
        set_number(ROOT, given.version)
        return print(f"The code says {given.version} now. Commit it, and bring it to `main` with a pull request.")
    if given.lines:
        if not out.is_dir() or not run("git", "tag", "--list", f"v{given.version}"):
            raise SystemExit(f"Version {given.version} was not made in this folder.")
        return say_how(given.version)
    if not given.what:
        raise SystemExit('Say what is new, for the people who get it: --what "Corners can be rounded"')
    if out.exists() or run("git", "tag", "--list", f"v{given.version}"):
        raise SystemExit(f"Version {given.version} was made already.")
    if run("git", "status", "--porcelain"):
        raise SystemExit("Commit your changes first: a release is made of what is committed.")
    first = not run("git", "tag")
    if not first:
        window_has_its_number(ROOT)
    notes(ROOT, given.version)
    if not first and f'"{given.version}"' not in (ROOT / NUMBER).read_text(encoding="utf-8"):
        raise SystemExit(f"The code doesn't say {given.version} yet. That comes to `main` with a pull request: uv run python tools/release.py {given.version} --number")
    with tempfile.TemporaryDirectory(prefix="open-maker-apps-") as empty:
        wanted = {WINDOWS: given.tried or "", **({LINUX: given.tried_linux} if given.tried_linux else {})} if given.run else {}
        apps = {which: made_by_github(given.run, tried.lower(), given.version, ROOT, Path(empty), which, leave=given.leave_installers) for which, tried in wanted.items()}
        numbers = {of_the_same_code(app, given.version, ROOT, which) for which, app in apps.items()} or {time.gmtime()}
        if len(numbers) > 1:
            raise SystemExit("The apps for Windows and Linux have two different numbers, so they are not of one run. Nothing was done.")
        (at,) = numbers
        signed_by = fits(ROOT, given.key, first)
        build = head = ""
        approved = {}
        if given.approval_helper:
            if set(apps) != {WINDOWS, LINUX}:
                raise SystemExit("Automatic approval needs both tested installers.")
            approved = {app.name: checksum_of(app) for app in apps.values()}
            head = run("git", "rev-parse", "HEAD")
            build = " ".join([given.version, head, given.run, approved[apps[WINDOWS].name], approved[apps[LINUX].name]])
            what_is_left_to_test(checked(ROOT))
            if run("git", "rev-parse", "HEAD") != head:
                raise SystemExit("The release commit changed during testing.")
            print(f"Approve Open Maker {given.version} at {head}, CI {given.run}.", *[f"{name} SHA-256 {digest}" for name, digest in approved.items()], sep="\n")
            print("The app for the Mac is made of this commit after the approval, so it has no checksum yet.")
        with unlocked(given.key, given.approval_helper, build) as opened:
            if head:
                still(head, ROOT)
            make(given.version, given.what, out, first, signed_by, given.key, opened, at, apps, approved, head)

    print(f"\nVersion {given.version} is in {out.relative_to(ROOT)}. Nothing is published yet.\n")
    if not given.approval_helper:
        say_how(given.version)


def say_how(version: str) -> None:
    steps = publishing(version, ROOT, on_github(REPO), on_github(PRIVATE))
    for number, (why, *commands) in enumerate(steps, 1):
        print(f"{f'{number}. ' if len(steps) > 1 else ''}{why}\n")
        if commands:
            print(f"    cd {ROOT} && {' && '.join(commands)}\n")


def make(version: str, what: list[str], out: Path, first: bool, signed_by: str, key: Path, opened: dict[str, str], at: time.struct_time, apps: dict[str, Path], approved: dict[str, str], commit: str = "") -> None:
    """Nothing in the repository changes before everything is tested. So one can always begin again."""

    if not approved:
        what_is_left_to_test(checked(ROOT))

    installer = ROOT / "install.sh"
    installer.write_text(SIGNED_BY.sub(f"  signed_by='{signed_by}'", installer.read_text(encoding="utf-8")), encoding="utf-8")
    set_number(ROOT, version)
    if changed := run("git", "status", "--porcelain"):  # nothing, when an attempt before this one came as far
        if not first:
            raise SystemExit(f"This would change what is committed, and so what everybody can read on GitHub. Bring it to `main` with a pull request first:\n{changed}")
        show("git", "add", "-A")
        alone = run("git", "rev-list", "--count", "HEAD") == "1"  # then it stays the one first commit
        show("git", "commit", "--quiet", *(["--amend", "--no-edit"] if alone else ["--message", f"Open Maker {version}"]))

    with tempfile.TemporaryDirectory(prefix="open-maker-release-") as held:
        made = Path(held) / version
        made.mkdir()
        public = key.with_name(f"{key.name}.pub")
        pack(ROOT, version, what, public, made, at, opened, commit or "HEAD", sign_as=developer_id(ROOT))
        if (ROOT / "desktop" / "release.sh").is_file():
            print("Making the app")
            show("sh", "desktop/release.sh", str(made))
            show("uv", "run", "python", "tools/in_the_apps.py", str(ROOT / "desktop" / "release.noindex" / "mac-arm64" / "Open Maker.app"))  # nothing in it that nobody knows of
            here = {which: app for which, app in apps.items() if app.is_file()}  # the others stayed at GitHub
            for app in here.values():
                shutil.copy(app, made)
            if commit:
                still(commit, ROOT)  # the app for the Mac was made of this folder in the meantime
            sign_list(version, what, public, made, at, opened, approved=approved, elsewhere={app.name: checksum_of(app) for which, app in apps.items() if which not in here}, window=json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))["window"])
            under_one_name(version, made, MAC, *here)
        print("Installing it once, in a folder of its own")
        try_it(made, Path(held) / "home")
        out.parent.mkdir(exist_ok=True)
        shutil.move(made, out)
    (out.parent / f"notes-{version}.md").write_text(notes(ROOT, version), encoding="utf-8")
    show("git", "tag", f"v{version}")


def still(commit: str, root: Path) -> None:
    """An approval is for one commit, and the answer may take minutes. So this looks again whether the folder is that commit, and no file in it another one."""

    if run("git", "rev-parse", "HEAD", folder=root) != commit or run("git", "status", "--porcelain", folder=root):
        raise SystemExit(f"This folder isn't what was approved any more, which was {commit}. Nothing is published. Look at what has changed, and start again.")


def what_is_left_to_test(done: set[str]) -> None:
    if {"Python", "Mac"} <= done:
        print("GitHub has tested exactly these files, also on its Macs. So that isn't done here again.")
    else:
        print("Testing, because it isn't certain that GitHub has tested exactly these files")
        show("uv", "run", "--group", "dev", "pytest", "-q")
        show("uv", "run", "--group", "dev", "ruff", "check", ".")
    if "Page" not in done:
        print("Testing the page")
        show("npm", "ci", "--no-audit", "--no-fund", "--loglevel=error", folder=ROOT / "web")
        show("npm", "run", "--silent", "lint", folder=ROOT / "web")
        show("npm", "test", "--silent", folder=ROOT / "web")
        show("npm", "run", "--silent", "build", folder=ROOT / "web")


def notes(root: Path, version: str) -> str:
    """What CHANGELOG.md says about this version. It is what people read beside the download, and there a link to a file of ours needs its whole address."""

    found = re.search(rf"^## {re.escape(version)}(?![\w.]).*?\n(.*?)(?=^## |\Z)", (root / "CHANGELOG.md").read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    if not found or not found[1].strip():
        raise SystemExit(f"CHANGELOG.md says nothing about {version} yet. Write there what is new, under a heading that begins with “## {version}”.")
    return re.sub(r"\]\((?!https?:|mailto:|#)([^)]+)\)", rf"](https://github.com/{REPO}/blob/v{version}/\1)", found[1].strip()) + "\n"


def on_main(root: Path) -> bool:
    """Whether GitHub's `main` is exactly what this folder has. It only reads."""

    try:
        asked = subprocess.run(["gh", "api", f"repos/{REPO}/commits/main", "--jq", ".sha"], capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return asked.returncode == 0 and asked.stdout.strip() == run("git", "rev-parse", "HEAD", folder=root)


def checked(root: Path) -> set[str]:
    """Which checks of .github/workflows/ci.yml were green for exactly the files that are here: "Python", "Mac", "Page". None, when that isn't certain. It only reads.

    They ran in the pull request, on its last commit. What was merged is another commit, so the files of both are compared. "All checks" alone
    says too little: it is green, too, when a check was left out because the change couldn't have broken it.
    """

    try:
        owner, name = REPO.split("/")
        asked = subprocess.run(["gh", "api", "graphql", "-f", f"query={MAIN}", "-f", f"owner={owner}", "-f", f"name={name}"], capture_output=True, text=True, timeout=30, check=True)
        main = json.loads(asked.stdout)["data"]["repository"]["ref"]["target"]
        (last,) = (one["commits"]["nodes"][0]["commit"] for one in main["associatedPullRequests"]["nodes"] if one["mergeCommit"] == {"oid": main["oid"]})
        said: dict[str, set[str]] = {}
        for one in (run for suite in last["checkSuites"]["nodes"] for run in suite["checkRuns"]["nodes"]):
            said.setdefault(one["name"].split(",")[0], set()).add(one["conclusion"])  # "Mac, part 1 of 4"
        green = {name for name, all_of_it in said.items() if all_of_it == {"SUCCESS"}}
        same = (main["oid"], last["tree"]["oid"]) == tuple(run("git", "rev-parse", "HEAD", "HEAD^{tree}", folder=root).split())
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError):
        return set()
    return green if same and "All checks" in green else set()


def on_github(name: str) -> str:
    """"PUBLIC" or "PRIVATE", "" when there is no such repository, and "?" when GitHub can't be asked. It only reads."""

    try:
        asked = subprocess.run(["gh", "repo", "view", name, "--json", "nameWithOwner,visibility"], capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "?"
    if asked.returncode:
        return "" if "Could not resolve to a Repository" in asked.stderr else "?"
    found = json.loads(asked.stdout)
    return found["visibility"] if found["nameWithOwner"].lower() == name.lower() else ""  # a renamed one still answers to its old name


def publishing(version: str, root: Path, here: str, private: str) -> list[tuple[str, ...]]:
    """What is left to do: each step with its reason, and then its commands. This program starts none of them.

    ``here`` and ``private`` say what GitHub has under the two names.
    """

    # Not as a "pre-release": GitHub would leave it out of `latest`, where everybody's Open Maker looks.
    put_up = f'gh release create v{version} dist/{version}/* --repo {REPO} --verify-tag --title "Open Maker {version}" --notes-file dist/notes-{version}.md'
    release = [f"git push https://github.com/{REPO}.git HEAD:refs/heads/main refs/tags/v{version}", put_up]
    if here == "PUBLIC":
        if not on_main(root):
            return [(f"This is not what `main` on GitHub has, or GitHub could not be asked, so no line stands here. A version is made of `main` as everybody sees it. Look at that first, and then: uv run python tools/release.py {version} --lines",)]
        return [(f"This publishes version {version}, for everybody who has Open Maker. npm gets it by itself a few minutes later:", f"git push https://github.com/{REPO}.git refs/tags/v{version}", put_up)]
    if "?" in (here, private):
        return [(f"GitHub could not be asked what is there already, so no line stands here. Look whether you are online and signed in (gh auth status), and then: uv run python tools/release.py {version} --lines",)]
    if here and private:
        return [(f"{REPO} and {PRIVATE} are both there, and neither is public. That was not planned, so no line stands here. Look at the two first.",)]
    about = "Design real things with your own AI. A free alternative to Claude's 3D Builds, on your own computer."
    topics = "text-to-cad,ai-cad,cad,3d-printing,3d-modeling,3d-builds-alternative,parametric-design,build123d,stl,3mf,step,claude-code,codex,local-first,macos"
    made = (
        f"This makes the public repository, with only `main` and version {version} in it, and publishes that version:",
        f'gh repo create {REPO} --public --homepage https://afterlight.engineering --description "{about}"', *release, f"gh repo edit {REPO} --enable-discussions --enable-wiki=false --add-topic {topics}",
    )  # fmt: skip
    if not here:
        return [made]
    follow = [f"git remote set-url {name} https://github.com/{PRIVATE}.git" for name in pointing_at(root)]
    return [
        (f"This gives the private repository its new name, {PRIVATE}, and leaves everything in it as it is:", f"gh repo rename {PRIVATE.split('/')[1]} --repo {REPO} --yes", *follow),
        (f"Wait here. From the next step on the old address is the public one, so whoever still pushes to it, like a session in the cloud or another folder, would publish that work. Point each of them at https://github.com/{PRIVATE}.git, or end it.",),
        made,
    ]


def pointing_at(root: Path) -> list[str]:
    """The names under which this folder knows the repository."""

    ours = re.compile(rf"(https://github\.com/|(ssh://)?git@github\.com[:/]){re.escape(REPO)}(\.git)?/?\Z", re.IGNORECASE)
    return [name for name in run("git", "remote", folder=root).split() if ours.match(run("git", "remote", "get-url", name, folder=root))]


def fits(root: Path, key: Path, first: bool = False) -> str:
    """The installer has to know the key that signs, or nobody could install what is released."""

    known = SIGNED_BY.search((root / "install.sh").read_text(encoding="utf-8"))
    public = key.with_name(f"{key.name}.pub")
    if not key.is_file() or not public.is_file():
        raise SystemExit(f"There is no key at {key}, so nothing was done. It is made once, with: ssh-keygen -t ed25519 -f {key} -C open-maker-release")
    kind, letters = public.read_text(encoding="utf-8").split()[:2]
    ours = f"open-maker {kind} {letters}"
    if not known or known[1] != ours and not (first and known[1] == ""):
        raise SystemExit(f"install.sh doesn't know the key at {key}, so nobody could install what it signs. Nothing was done.")
    return ours


@contextlib.contextmanager
def unlocked(key: Path, helper: Path | None = None, build: str = "") -> Iterator[dict[str, str]]:
    """Ask for the passphrase now, not after minutes of tests. The open key lies in memory only, and only until the end.

    It is held by an agent of its own, which lives as long as the small program that it started. That one waits for this
    program, so both are gone when this one ends, also when it is killed.

    With a ``helper``, nobody types it here. ssh-add starts that program, which is told in OM_BUILD what is about to be signed: the version, the
    commit, the run and both checksums. It gives the passphrase only once somebody has approved that, and then leaves a file at OM_APPROVED.
    When that file is there already it has to end without an answer: the passphrase was wrong, and ssh-add would ask for it forever.
    """

    with tempfile.TemporaryDirectory(prefix="om-") as held:
        door = Path(held) / "agent"
        opened = {**os.environ, "SSH_AUTH_SOCK": str(door)}
        held_by = subprocess.Popen(["/usr/bin/ssh-agent", "-a", str(door), "/bin/cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        try:
            while not door.exists() and held_by.poll() is None:
                time.sleep(0.02)
            ask = opened.copy()
            proof = Path(held) / "approved"
            if helper:
                ask.update(SSH_ASKPASS=str(helper), SSH_ASKPASS_REQUIRE="force", OM_BUILD=build, OM_APPROVED=str(proof))
            if subprocess.run(["/usr/bin/ssh-add", "-q", str(key)], env=ask, check=False).returncode:
                if helper:
                    raise SystemExit("The release key stayed locked. Check release approval and the saved passphrase before resuming.")
                raise SystemExit("The key did not open: that was not its passphrase. Nothing was done, and you can start again.")
            if helper and not proof.is_file():
                raise SystemExit("No approval was recorded. Check that the signing key needs a passphrase.")
            yield opened
        finally:
            subprocess.run(["/usr/bin/ssh-add", "-q", "-D"], env=opened, check=False)  # forgotten at once
            held_by.communicate()


def _packed(text: str) -> str:
    """How the app is packed, without what stands under `deb`: that only says what comes along when somebody installs it on Ubuntu. Whoever
    has the app has that already, and nobody on a Mac should fetch a new one for it."""

    return re.sub(r"(?m)^deb:\n(?:[ \t].*\n|\n)*", "", text.replace("\r\n", "\n") + "\n").strip()


def window_has_its_number(root: Path) -> None:
    """Open Maker brings its own new versions, but the window around it comes only with a new app. An app asks for one when `window` in
    desktop/package.json is higher than its own. So when nobody raises it, everybody keeps the old window: from 0.1.1 to 0.1.6 that was so."""

    def about(text: str) -> tuple[int, dict[str, str]]:
        package = json.loads(text)
        return package["window"], {name: package["devDependencies"].get(name) for name in WINDOW_WITH}

    last = run("git", "tag", "--list", "v*", "--sort=-v:refname", folder=root).split("\n")[0]
    if not last:
        raise SystemExit("No version is here to compare the window with. Fetch the tags first: git fetch --tags")
    (number, made_with), (before, was_made_with) = about((root / PACKAGE).read_text(encoding="utf-8")), about(run("git", "show", f"{last}:{PACKAGE}", folder=root))
    changed = run("git", "diff", "--name-only", last, "--", *WINDOW, folder=root).split()
    if PACKED in changed and _packed((root / PACKED).read_text(encoding="utf-8")) == _packed(run("git", "show", f"{last}:{PACKED}", folder=root)):
        changed.remove(PACKED)
    changed += [name for name in WINDOW_WITH if made_with[name] != was_made_with[name]]
    if changed and number <= before:
        raise SystemExit(f"The window around Open Maker has changed since {last} ({', '.join(changed[:4])}{' and more' if len(changed) > 4 else ''}). Raise `window` in {PACKAGE} to {before + 1}, or nobody who has the app gets it.")
    print(f"The window has the number {number}. {f'It changed since {last}, which had {before}.' if changed else f'It is the one of {last}.'}")


def set_number(root: Path, version: str) -> None:
    if version in USED_UP:
        raise SystemExit(f"npm has had {version} already, and it never gives a number twice. Take 1.0.2 or 1.1.0.")
    file = root / NUMBER
    file.write_text(re.sub(r'__version__ = "[^"]*"', f'__version__ = "{version}"', file.read_text(encoding="utf-8")), encoding="utf-8")
    for starter in (root / "npm" / "package.json", root / "claude-plugin" / ".claude-plugin" / "plugin.json"):  # `npx open-maker`, and the plugin for Claude
        if starter.is_file():
            starter.write_text(re.sub(r'(?m)^(  "version": )"[^"]*"', rf'\1"{version}"', starter.read_text(encoding="utf-8")), encoding="utf-8")
    app = root / "desktop" / "package.json"
    if app.is_file():
        about = json.loads(app.read_text(encoding="utf-8"))
        app.write_text(json.dumps({**about, "version": version}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        lock = app.with_name("package-lock.json")
        if lock.is_file():
            held = json.loads(lock.read_text(encoding="utf-8"))
            held["version"] = held["packages"][""]["version"] = version
            lock.write_text(json.dumps(held, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pack(root: Path, version: str, what: list[str], key: Path | None, out: Path, at: time.struct_time | None = None, opened: dict[str, str] | None = None, commit: str = "HEAD", sign_as: str = "") -> None:
    """What `install.sh` fetches: the code as it is committed, and the list that names it.

    ``sign_as``: the Developer ID for our own libraries for the Mac. Apple looks into this archive, too, and refuses the whole app when one of them
    isn't signed. Only the Mac that makes a release has it, so what GitHub packs is without, and so is what is compared with that.
    """

    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"open-maker-{version}.tar.gz"
    # The apps have their own files. Whoever installs this doesn't need their code, nor the film and the pictures of the README.
    with tempfile.TemporaryDirectory() as work:
        extra = []
        if (root / "tools/build_rays.py").is_file():
            show("uv", "run", "--locked", "--script", "tools/build_rays.py", work, folder=root)
            if sign_as:
                show("/usr/bin/codesign", "--force", "--timestamp", "--options", "runtime", "--sign", sign_as, *map(str, sorted(Path(work).glob("trace-*-macos.so"))))
            extra = [f"--prefix=open-maker-{version}/open_maker/parts/", *(f"--add-file={path}" for path in sorted(Path(work).glob("trace-*.so")))]
        run("git", "archive", "--format=tar.gz", *extra, f"--prefix=open-maker-{version}/", f"--output={archive}", commit, "--", ".", ":(exclude)desktop", *(f":(exclude)docs/{name}" for name in ("brand", "gallery", "made")), folder=root)
    shutil.copy(root / "install.sh", out / "install.sh")
    sign_list(version, what, key, out, at or time.gmtime(), opened)


def developer_id(root: Path) -> str:
    """Whose signature the app gets: what desktop/signed.yml says. Nothing where there is no app to make."""

    signed = root / "desktop" / "signed.yml"
    if not signed.is_file():
        return ""
    found = re.search(r"^  identity: (.+)$", signed.read_text(encoding="utf-8"), re.MULTILINE)
    if not found:
        raise SystemExit("desktop/signed.yml names no identity, so Apple would refuse the app.")
    return found[1]


def sign_list(version: str, what: list[str], key: Path | None, out: Path, at: time.struct_time, opened: dict[str, str] | None = None, window: int = 0, *, approved: dict[str, str] | None = None, elsewhere: dict[str, str] | None = None) -> None:
    """The list names every file that lies there by now, so the app can trust it as well. And those that lie ``elsewhere``, with their checksums.

    ``window``: the number of the app's window (desktop/package.json). Only when that is higher does somebody's app fetch the new one.
    """

    for signed in (out / "latest", out / "latest.sig"):
        signed.unlink(missing_ok=True)
    archive = out / f"open-maker-{version}.tar.gz"
    hashes = dict(sorted({**(elsewhere or {}), **{file.name: checksum(file) for file in out.iterdir()}}.items()))
    if approved and not approved.items() <= hashes.items():
        raise SystemExit("A tested installer changed after approval. Nothing will be signed for publication.")
    lines = [
        f"version {version}",
        f"number {time.strftime('%Y%m%d%H%M%S', at)}",  # which of two is newer
        f"date {time.strftime('%Y-%m-%d', at)}",
        f"sha256 {hashes[archive.name]}",
        *([f"window {window}"] if window else []),
        *(f"file {digest} {name}" for name, digest in hashes.items()),
        *(f"what {' '.join(one.split())}" for one in what),
    ]
    (out / "latest").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if key:
        subprocess.run(["/usr/bin/ssh-keygen", "-q", "-Y", "sign", "-f", str(key), "-n", "open-maker-release", str(out / "latest")], env=opened, check=True)


def ask_github(where: str) -> dict[str, Any]:
    """What GitHub says about something of ours. It only reads."""

    try:
        return json.loads(subprocess.run(["gh", "api", f"repos/{REPO}/{where}"], capture_output=True, text=True, timeout=60, check=True).stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise SystemExit(f"GitHub could not be asked about {where}, so nothing was done. Look whether you are online and signed in: gh auth status") from exc


def made_by_github(number: str, tried: str, version: str, root: Path, into: Path, which: str = WINDOWS, *, leave: bool = False) -> Path:
    """The app of that run for Windows or Linux, in an empty folder. The run has to be ours, green, and of exactly the files that are here, the app's
    own included: those aren't in the archive that lies beside the installer. And it has to be the file that somebody tried.

    With ``leave`` the app itself stays at GitHub. What comes is what lies beside it, and the checksum that its test noted."""

    if not number.isdigit() or (tried != "ci" and not re.fullmatch(r"[0-9a-f]{64}", tried)):
        raise SystemExit("--run takes the number of a run on GitHub, and --tried and --tried-linux the SHA-256 of the file that somebody tried, 64 letters long.")
    seen = ask_github(f"actions/runs/{number}")
    wrong = [
        why
        for right, why in (
            ((seen.get("head_repository") or {}).get("full_name") == REPO, "it is of somebody else's copy of Open Maker"),
            (seen.get("path") == ".github/workflows/ci.yml" and seen.get("event") == "pull_request", "it is not the check of a pull request"),
            (seen.get("conclusion") == "success", "it isn't finished, or not green"),
            (ask_github(f"git/commits/{seen.get('head_sha')}")["tree"]["sha"] == run("git", "rev-parse", "HEAD^{tree}", folder=root), "it is of other files than those that are here"),
        )
        if not right
    ]
    if wrong:
        raise SystemExit(f"The run {number} can't be taken: {' and '.join(wrong)}. Nothing was done.")
    name, what = BY_GITHUB[which]
    if tried == "ci":
        jobs = ask_github(f"actions/runs/{number}/jobs?per_page=100")["jobs"]
        tested = [job["conclusion"] for job in jobs if job["name"] == f"Installer for {name.title()} / made and tried"]
        if tested != ["success"]:
            raise SystemExit(f"The installation test for {name} did not pass.")
    print(f"Fetching the checksum of the {what}" if leave else f"Fetching the {what}, some hundred megabytes")
    show("gh", "run", "download", number, "--repo", REPO, "--name", f"{name}-checksum" if leave else name, "--dir", str(into / name))
    app = into / name / CALLED[which].format(version)
    receipt = app.parent / NOTED
    if (tried == "ci" or leave) and (not receipt.is_file() or receipt.is_symlink() or not re.fullmatch(r"[0-9a-f]{64}", noted(receipt))):
        raise SystemExit(f"The installation test for {name} left no checksum.")
    if tried == "ci":
        tried = noted(receipt)
    if leave and not app.exists() and noted(receipt) == tried:
        return app
    if not app.is_file() or app.is_symlink() or checksum(app) != tried:
        raise SystemExit(f"The {what} of this run is not the file that somebody tried. Nothing was done.")
    return app


def of_the_same_code(app: Path, version: str, root: Path, which: str = WINDOWS) -> time.struct_time:
    """The time that the app for Windows or Linux has its number from. The whole version gets the same one: otherwise everybody
    who has just installed it would be offered the same version again. Beside it lie its list and its code, and that has to be the code
    that is here."""

    beside, called = app.parent, CALLED[which].format(version)
    itself = called if app.is_file() else NOTED  # it may have stayed at GitHub
    if app.name != called or not all((beside / name).is_file() for name in (itself, "latest", f"open-maker-{version}.tar.gz")):
        raise SystemExit(f"What GitHub made has to be {called}, with two files beside it.")
    with tempfile.TemporaryDirectory() as name:
        pack(root, version, [], None, Path(name))
        if _inside(Path(name) / f"open-maker-{version}.tar.gz") != _inside(beside / f"open-maker-{version}.tar.gz"):
            raise SystemExit(f"The {BY_GITHUB[which][1]} holds other code than this folder. Take the one of the last commit of the pull request.")
    return time.strptime(re.search(r"^number (\d{14})$", (beside / "latest").read_text(encoding="utf-8"), re.MULTILINE)[1], "%Y%m%d%H%M%S")  # type: ignore[index]


def _inside(archive: Path) -> dict[str, str]:
    with tarfile.open(archive) as files:
        return {one.name: hashlib.sha256(files.extractfile(one).read()).hexdigest() for one in files if one.isfile()}  # type: ignore[union-attr]


def under_one_name(version: str, made: Path, *names: str) -> None:
    """The same file with a second name, so it takes no room. The list doesn't name it: what it says of the first one holds for both."""

    for always in names:
        app = made / CALLED[always].format(version)
        if not app.is_file():
            raise SystemExit(f"{app.name} is missing, so the button in the README would lead nowhere. No release was made.")
        os.link(app, made / always)


def noted(receipt: Path) -> str:
    return receipt.read_text(encoding="ascii").strip().lower()


def checksum_of(app: Path) -> str:
    """Also when the app itself stayed at GitHub: then it is what its test noted there."""

    return checksum(app) if app.is_file() else noted(app.parent / NOTED)


def checksum(file: Path) -> str:
    with file.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def try_it(made: Path, home: Path) -> None:
    """The way anybody does, but from these files and into an empty home folder."""

    home.mkdir()
    cache = run("uv", "cache", "dir")  # what this computer has already isn't fetched again
    subprocess.run(["/bin/sh", str(made / "install.sh"), "--quiet"], env={**os.environ, "HOME": str(home), "UV_CACHE_DIR": cache, "OPEN_MAKER_FROM": made.as_uri()}, check=True)


def run(*command: str, folder: Path = ROOT) -> str:
    return subprocess.run(command, cwd=folder, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def show(*command: str, folder: Path = ROOT) -> None:
    if subprocess.run(command, cwd=folder, check=False).returncode:
        raise SystemExit(f"{' '.join(command)} did not work. No release was made.")


if __name__ == "__main__":
    main()
