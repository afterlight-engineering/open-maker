#!/bin/sh
# Which checks a change needs, for .github/workflows/ci.yml. Prints one line for each: "page=yes" or "page=no".
#
#     git diff --name-only --no-renames origin/main... | sh tools/what_changed.sh -     what your branch would need
#
# A file that nobody thought of here counts for the Mac, and for Windows and Linux with it: rather one test too many. Texts, the page and
# the app need none there, but whoever changes the checks themselves gets all of them. The app has tests of its own, and shows
# all that Open Maker does.
set -eu

if [ "${1:-}" = - ]; then
  files=$(cat)
elif [ "${EVENT:-pull_request}" = pull_request ]; then
  files=$(git diff --name-only --no-renames HEAD^1 HEAD) # a file that got another name counts under both
else
  files=.github/workflows/ci.yml # by hand and once a week: everything
fi

page=no libraries=no mac=no app=no
while IFS= read -r file; do
  case "$file" in
    .github/workflows/ci.yml | tools/what_changed.sh | tests/conftest.py) page=yes libraries=yes mac=yes ;;
    uv.lock | pyproject.toml) libraries=yes mac=yes ;;
    THIRD_PARTY.md | tools/third_party.py | web/public/licences.txt) libraries=yes page=yes ;;
    web/package.json | web/package-lock.json) libraries=yes page=yes ;;
    desktop/package.json | desktop/package-lock.json) libraries=yes ;;
    web/* | open_maker/page/*) page=yes ;;
    desktop/windows/*) mac=yes ;; # Open Maker's own tests start it (tests/test_update_windows.py)
    '' | *.md | docs/* | .github/* | desktop/*) ;;
    *) mac=yes ;;
  esac
  case "$file" in
    *.md) ;;
    .github/workflows/ci.yml | .github/workflows/windows-installer.yml | .github/workflows/linux-installer.yml | tools/what_changed.sh | tools/release.py | uv.lock | pyproject.toml) app=yes ;;
    desktop/* | open_maker/* | web/* | install.sh | start) app=yes ;;
  esac
done <<EOF
$files
EOF
echo "page=$page"
echo "libraries=$libraries"
echo "mac=$mac"
echo "app=$app"
