#!/bin/sh
# Install Open Maker the way anybody does, into an empty home folder, use it without an AI, and remove it again:
#
#     sh tools/from_zero.sh
#
# GitHub does this each week and after each release (`.github/workflows/install.yml`). It takes what is published. To try a
# release before that, say where it lies: OPEN_MAKER_FROM="file://$PWD/dist/0.2.0" sh tools/from_zero.sh
#
# It works in a folder of its own, which it names at the end, and leaves your own Open Maker alone. Like every shell script
# here it deletes nothing. That folder takes about 1 GB, until you delete it.
set -eu
from="${OPEN_MAKER_FROM:-https://github.com/afterlight-engineering/open-maker/releases/latest/download}"
place=$(cd "$(mktemp -d "${TMPDIR:-/tmp}/open-maker-from-zero.XXXXXX")" && pwd -P)
home="$place/home"
said="$place/said"
mkdir "$home" "$home/.Trash" "$place/tmp"

stop() {
  echo "$1" >&2
  if [ -f "$said" ]; then tail -20 "$said" >&2; fi
  echo "Everything is still in $place" >&2
  exit 1
}

# A Mac that has nothing yet: no setting of this one, no uv, no other Python. No browser is opened either.
as_somebody_new() {
  env -i HOME="$home" TMPDIR="$place/tmp" PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=en_US.UTF-8 BROWSER=/usr/bin/true \
    ${OPEN_MAKER_FROM:+OPEN_MAKER_FROM="$OPEN_MAKER_FROM"} "$@"
}

running() { pgrep -f "$home/" || true; }
itself() { pgrep -f "$home/.*/bin/open-maker" || true; }
trap 'running | xargs kill 2>/dev/null || true' EXIT # however this ends, nothing goes on running
trap 'exit 1' HUP INT TERM

# Wait until it says where it is, and remember that in `address`.
wait_until_it_runs() {
  waited=0
  address=
  while [ -z "$address" ]; do
    sleep 1
    waited=$((waited + 1))
    [ "$waited" -lt "$1" ] || stop "It did not start within $1 seconds."
    kill -0 "$started" 2>/dev/null || stop "It ended before it had started."
    address=$(sed -n 's/^  Open Maker .* is running at \(http[^ ]*\)$/\1/p' "$said")
  done
  # The address has a word in it that lets one in. After that a cookie does.
  curl -fsSL -b "$place/cookies" -c "$place/cookies" "$address" | grep -q "<title>" || stop "It shows no page."
  address=${address%%\?*}
}

# `ends_with HUP`: what a closed window of the Terminal sends. Only Open Maker itself is told. What it started has to end with it.
ends_with() {
  itself | xargs kill "-$1"
  waited=0
  while [ -n "$(running)" ]; do
    sleep 1
    waited=$((waited + 1))
    [ "$waited" -lt 20 ] || stop "It was told to stop, and something of it is still running: $(running | xargs ps -o command= -p)"
  done
}

get() { curl -fsS -b "$place/cookies" "$@"; }
ask() { get -H "Content-Type: application/json" "$@"; }
field() { plutil -extract "$1" raw -o - -; }

echo "Installing it, with the command from the README"
# shellcheck disable=SC2016 # the new shell is the one that fills it in
as_somebody_new FROM="$from" sh -c 'curl -fsSL "$FROM/install.sh" | sh' > "$said" 2>&1 &
started=$!
wait_until_it_runs 900
grep "is ready" "$said"

echo "Opening a design of ours, and drawing it with another size"
get "$address" > /dev/null
waited=0
until get "${address}api/health" | grep -q '"examples_state":"here"'; do
  sleep 1
  waited=$((waited + 1))
  [ "$waited" -lt 60 ] || stop "Our designs did not come from the server."
done
drawn=$(ask -d '{"name": "name-tag"}' "${address}api/examples") || stop "The design was not opened."
design=$(printf '%s' "$drawn" | field data.design.id)
# It opens from a finished shape. Only with another size does this Mac draw it.
ask -d "{\"design\": \"$design\", \"number\": 1, \"sizes\": {\"length\": 80}}" "${address}api/resize" > /dev/null || stop "It was not drawn."
for kind in stl 3mf step; do
  get "${address}api/designs/$design/2.$kind" -o "$place/drawn.$kind" || stop "There is no $kind of it."
done
[ "$(wc -c < "$place/drawn.stl")" -gt 1000 ] || stop "The STL is empty."
unzip -tq "$place/drawn.3mf"
echo "Closing it"
ends_with HUP

echo "Starting it again, with the command that it named"
as_somebody_new "$home/.open-maker/open-maker" --no-browser > "$said" 2>&1 &
started=$!
wait_until_it_runs 60
get "${address}api/designs/$design" | field data.design.title || stop "The design from before is gone."
ends_with TERM

echo "Removing it"
as_somebody_new "$home/.local/bin/open-maker" remove
[ -d "$home/Open Maker/$design" ] || stop "The design went along with the program."

# The designs, the settings and the Trash are there on purpose. An empty folder is nobody's business, and neither is the
# empty file by which uv knows that it runs only once: the Mac itself tidies that away.
left=$(
  cd "$home"
  find . -path "./.Trash/*" -prune -o -path "./Open Maker/*" -prune -o -path "./Library/Application Support/Open Maker/*" -prune -o ! -type d -print
  find "$place/tmp" -mindepth 1 -maxdepth 1 ! \( -name "uv-*.lock" -size 0 \)
)
[ -z "$left" ] || stop "It left something behind:
$left"
echo "It installs, draws, stops and goes, and leaves nothing behind but the designs, the settings and what is in the Trash."
echo "What was tried lies in $place"
