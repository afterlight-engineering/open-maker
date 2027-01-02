#!/bin/sh
# Do the three ways to get Open Maker still work, as the README names them: the button, the line for the Terminal, and npx?
#
#     sh tools/three_ways.sh
#
# GitHub does this every day and after each release (`.github/workflows/install.yml`). It fetches and compares, and installs
# nothing: that is `from_zero.sh`. To try a release before it is out: OPEN_MAKER_FROM="file://$PWD/dist/0.2.0" sh tools/three_ways.sh
set -eu
cd "$(dirname "$0")/.."
from="${OPEN_MAKER_FROM:-https://github.com/afterlight-engineering/open-maker/releases/latest/download}"
place=$(mktemp -d "${TMPDIR:-/tmp}/open-maker-three-ways.XXXXXX")

stop() {
  echo "$1" >&2
  exit 1
}

fetch() { curl -fsSL --retry 3 --connect-timeout 20 "$from/$1" -o "$place/$1" || stop "$2 $from/$1"; }
sum() { shasum -a 256 "$place/$1" | cut -d " " -f 1; }
signed() { awk -v name="$1" '$1 == "file" && $3 ~ name { print $2 }' "$place/latest"; }

fetch latest "The list of versions doesn't answer:"
fetch latest.sig "The signature of the list doesn't answer:"
sed -n "s/^  signed_by='\(.*\)'$/\1/p" install.sh > "$place/signers"
ssh-keygen -Y verify -f "$place/signers" -I open-maker -n open-maker-release -s "$place/latest.sig" < "$place/latest" > /dev/null ||
  stop "The list of versions isn't signed by us."

fetch Open-Maker.dmg "The button in the README leads nowhere:"
[ "$(sum Open-Maker.dmg)" = "$(signed 'mac-arm64[.]dmg$')" ] || stop "The button in the README doesn't bring the app that we signed."
echo "The button works"

if [ -n "$(signed 'windows-x64[.]exe$')" ]; then # a version may come out for the Mac alone
  fetch Open-Maker.exe "The button for Windows leads nowhere:"
  [ "$(sum Open-Maker.exe)" = "$(signed 'windows-x64[.]exe$')" ] || stop "The button for Windows doesn't bring the installer that we signed."
  echo "The button for Windows works"
fi

if [ -n "$(signed 'linux-amd64[.]deb$')" ]; then
  fetch Open-Maker.deb "The button for Linux leads nowhere:"
  [ "$(sum Open-Maker.deb)" = "$(signed 'linux-amd64[.]deb$')" ] || stop "The button for Linux doesn't bring the package that we signed."
  echo "The button for Linux works"
fi

fetch install.sh "The line for the Terminal leads nowhere:"
[ "$(sum install.sh)" = "$(signed '^install[.]sh$')" ] || stop "The line for the Terminal doesn't bring the installer that we signed."
echo "The line for the Terminal works"

# On a computer that isn't a Mac it only says so. That is enough to see that npm has it and that it starts.
npx --yes open-maker@latest --help 2>&1 | grep -q "Open Maker" || stop "npx open-maker doesn't answer."
echo "npx works"
