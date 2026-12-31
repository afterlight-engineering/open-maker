#!/bin/sh
# Install Open Maker, or bring it up to date. It is the same command for both:
#
#     curl -fsSL https://github.com/afterlight-engineering/open-maker/releases/latest/download/install.sh | sh
#
# It needs no administrator, and puts everything into one folder, .open-maker in your home folder:
#
#     open-maker           what you start; `open-maker update`, `open-maker back` and `open-maker remove`, too
#     versions/0.2.0-…/    a version, with its libraries. `current` points to the one in use, `previous` to the one before
#     shared/              Python, uv and what was fetched before, so that an update fetches only what is new
#
# A new version is put beside the old one, and has to draw something and show its page first. Only then is it used. Your designs lie in
# "Open Maker" in your home folder and your settings in Library/Application Support, or on Linux in .config: no update touches either.
#
# This script deletes nothing, anywhere. Versions that nobody uses any more are tidied away by Open Maker itself
# (open_maker/updates.py), and `open-maker remove` puts the folder into the Trash. It is the same on a Mac and on Linux.

# Everything stands in functions, so that nothing runs when the download broke off in the middle.
main() {
  set -eu
  if [ "$(uname -s)" = Darwin ]; then computer=Mac; else computer=computer; fi
  from="${OPEN_MAKER_FROM:-https://github.com/afterlight-engineering/open-maker/releases/latest/download}"
  # Who signs our list of versions. As long as this is empty there is no release, and nothing is installed.
  signed_by='open-maker ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOnI+Ycu+5qiyi0is+69PuuVOXrZBGmRjp3PnmLp4NP0'

  home="$HOME/.open-maker"
  quiet=
  if [ "${1:-}" = "--quiet" ]; then quiet=yes; fi
  case "$(uname -s)" in
    Darwin) [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 12 ] || stop "Open Maker needs macOS 12 or newer. This Mac has macOS $(sw_vers -productVersion)." ;;
    Linux)
      [ "$(uname -m)" = x86_64 ] || stop "On Linux, Open Maker runs only on ordinary (x86-64) processors for now. This one is $(uname -m)."
      [ -x /usr/bin/ssh-keygen ] || stop "Open Maker needs ssh-keygen, which looks at our signature. On Ubuntu: sudo apt install openssh-client" ;;
    *) stop "Open Maker runs on a Mac, on Windows and on Linux. For Windows there is an app: https://github.com/afterlight-engineering/open-maker/releases/latest" ;;
  esac
  [ -n "$signed_by" ] || stop "There is no release of Open Maker yet."

  held="$home/shared/fetched" # written over each time
  mkdir -p "$home/versions" "$held"
  # One at a time. A lock that is older than an hour, or than the last start of this computer, belongs to nobody any more.
  touch -t "$(started)" "$home/shared/started" 2>/dev/null || true
  if [ "$home/.installing" -ot "$home/shared/started" ] || [ -n "$(find "$home/.installing" -maxdepth 0 -mmin +60 2>/dev/null)" ]; then
    rmdir "$home/.installing" 2>/dev/null || true
  fi
  mkdir "$home/.installing" 2>/dev/null || later "Open Maker is being installed already."
  # `begun` still lies there only when the computer went off in the middle. Then files may be empty, and uv takes them as they are. It is a
  # folder, because a file could have lost its words as well.
  begun="$home/shared/begun"
  if [ -d "$begun" ]; then broke_off=yes; else broke_off=; fi
  trap '[ -n "$broke_off" ] || rmdir "$home/shared/begun" 2>/dev/null || true; rmdir "$home/.installing" 2>/dev/null || true' EXIT
  trap 'exit 1' HUP INT TERM

  fetch latest "The list of versions"
  brings_itself || check_signature
  version=$(field version "$held/latest")
  number=$(field number "$held/latest")
  case "$version" in '' | *[!0-9a-z.]* | .*) stop "The list of versions can't be read. Nothing was changed." ;; esac
  case "$number" in '' | *[!0-9]*) stop "The list of versions can't be read. Nothing was changed." ;; esac

  mine=0
  if [ -f "$home/current/.release" ]; then mine=$(field number "$home/current/.release"); fi
  if [ "$number" -le "$mine" ]; then
    echo "You have the newest version, $(field version "$home/current/.release")."
    write_command
    exit 0
  fi

  echo "Fetching version $version"
  fetch "open-maker-$version.tar.gz" "Version $version"
  echo "$(field sha256 "$held/latest")  $held/open-maker-$version.tar.gz" | compare ||
    later "What was fetched is not version $version. Nothing was changed."
  # Its own folder, also when a version comes out again. If an attempt broke off, the same files are written once more.
  folder="$version-$number"
  new="$home/versions/$folder"
  if [ -n "$broke_off" ]; then set_aside; broke_off=; fi
  mkdir -p "$begun"
  mkdir -p "$new"
  tar -xzf "$held/open-maker-$version.tar.gz" -C "$new" --strip-components 1
  : > "$held/open-maker-$version.tar.gz"
  cp "$held/latest" "$new/.release"

  if [ "$mine" = 0 ]; then
    echo "Preparing it. The first time this fetches Python and the drawing library, about 170 MB"
  else
    echo "Preparing version $version"
  fi
  export OPEN_MAKER_SHARED="$home/shared"
  unset OPEN_MAKER_HOME # set when the page asked for this: what is only tried shall not look for updates itself
  "$new/start" --prepare > "$held/out" 2>&1 || broken "could not be prepared"
  if [ "$mine" = 0 ]; then
    echo "Trying it. The first time your computer looks through the drawing library, which can take a minute"
  else
    echo "Trying whether version $version draws on this computer"
  fi
  "$new/start" --try > "$held/out" 2>&1 || broken "did not work"

  # All of it onto the disk, before anything counts on it. Without this a power cut in the next minute could leave empty files, and nobody
  # would look at them again.
  sync
  # The one to go back to is one that has really run here. The current one may have been put here quietly, and never started.
  if [ -L "$home/current" ] && [ ! -s "$home/on-trial" ]; then point previous "$(readlink "$home/current")"; fi
  point current "versions/$folder"
  echo new > "$home/on-trial" # until it has started for real once
  write_command
  echo "Version $version is ready"

  if [ -z "$quiet" ] && [ "$mine" = 0 ]; then
    echo
    echo "  Next time, start it with:  $(how_to_start)"
    rmdir "$begun"
    rmdir "$home/.installing"
    trap - EXIT
    exec "$home/open-maker"
  fi
}

# When this computer was started, as `touch` wants to have it.
started() {
  if [ "$computer" = Mac ]; then
    date -r "$(/usr/sbin/sysctl -n kern.boottime | sed 's/[^0-9]*\([0-9]*\).*/\1/')" +%Y%m%d%H%M.%S
  else
    date -d "@$(awk '$1 == "btime" { print $2 }' /proc/stat)" +%Y%m%d%H%M.%S
  fi
}

check_signature() {
  fetch latest.sig "The signature of the list"
  printf '%s\n' "$signed_by" > "$held/signers"
  /usr/bin/ssh-keygen -Y verify -f "$held/signers" -I open-maker -n open-maker-release -s "$held/latest.sig" < "$held/latest" >/dev/null 2>&1 ||
    stop "The list of versions is not signed by us. Nothing was changed."
}

# The app for Linux is made by GitHub, which doesn't have our key, so the list inside it isn't signed. It counts only for the installer that lies
# beside it: whoever could change that list could change this very file as well. A list with a signature is always looked at.
brings_itself() {
  [ "$computer" = computer ] || return 1
  case "$from" in file:///*) beside=$(printf %s "${from#file://}" | sed 's/%20/ /g') ;; *) return 1 ;; esac
  [ ! -e "$beside/latest.sig" ] && [ -f "$0" ] && [ "$(cd "$(dirname "$0")" && pwd -P)" = "$(cd "$beside" && pwd -P)" ]
}

# What an attempt left that ended with the computer goes aside, and Open Maker deletes it at its next start (tidy in open_maker/updates.py).
# The app has just put its own files there once more, and says so with UV_OFFLINE. Without it they are fetched again. Python stays when a
# version is in use, because that one runs with it.
set_aside() {
  aside="$home/versions/$folder.gone"
  mkdir -p "$aside"
  if [ "${UV_OFFLINE:-}" = 1 ]; then
    set -- "$home/shared/cache/builds-v0" "$home/shared/cache/sdists-v10" "$home/shared/cache/interpreter-v4"
  elif [ -e "$home/current" ]; then
    set -- "$home/shared/cache"
  else
    set -- "$home/shared/cache" "$home/shared/python" "$home/shared"/uv-*
  fi
  for left in "$new" "$@"; do
    if [ -e "$left" ]; then mv "$left" "$aside/$(basename "$left")-$$"; fi
  done
}

stop() {
  echo "$1" >&2
  exit 1
}

# Something for another try soon: only the internet was missing, or somebody else is at it. 75 tells Open Maker so
# (open_maker/updates.py). After anything else it waits a day.
later() {
  echo "$1" >&2
  exit 75
}

broken() {
  if [ "$1" = "could not be prepared" ] && grep -qiE "are you online|dns error|error sending request|failed to (fetch|download)|network|timed? ?out" "$held/out"; then
    later "Python or the drawing library could not be fetched. Are you online? What is there already isn't fetched twice."
  fi
  tail -5 "$held/out" >&2
  if [ -L "$home/current" ]; then
    stop "Version $version $1 on this $computer. Nothing was changed: you still have the one before."
  fi
  stop "Version $version $1 on this $computer. Please send us what stands above: hello@afterlight.engineering"
}

# GitHub's names have several addresses, and on some networks one of them never answers. Without the first limit each file would
# wait almost a minute for it. There is none for the whole time: slow internet is fine, as long as something comes.
fetch() {
  if command -v curl >/dev/null 2>&1; then
    curl -fsL --retry 2 --connect-timeout 10 --speed-limit 1000 --speed-time 20 "$from/$1" -o "$held/$1"
  else # Ubuntu brings this one instead
    case "$from" in file://*) cp "$(printf %s "${from#file://}" | sed 's/%20/ /g')/$1" "$held/$1" ;; *) wget -q --tries 3 --connect-timeout 10 --read-timeout 20 -O "$held/$1" "$from/$1" ;; esac
  fi || later "$2 could not be fetched. Are you online? Nothing was changed."
}

compare() { if command -v shasum >/dev/null 2>&1; then shasum -a 256 -c - >/dev/null 2>&1; else sha256sum -c - >/dev/null 2>&1; fi; }

# A line of the list: its name, a space, its value
field() { awk -v name="$1" '$1 == name { print $2; exit }' "$2"; }

# Let `current` or `previous` point somewhere else, in one step: there is no moment without it.
point() {
  ln -sfn "$2" "$home/.$1.new"
  if [ "$computer" = Mac ]; then mv -fh "$home/.$1.new" "$home/$1"; else mv -fT "$home/.$1.new" "$home/$1"; fi
}

how_to_start() {
  case ":$PATH:" in
    *":$HOME/.local/bin:"*) echo "open-maker" ;;
    *) echo "~/.open-maker/open-maker" ;;
  esac
}

write_command() {
  cat > "$home/.open-maker.new" <<'COMMAND'
#!/bin/sh
# Open Maker. Written by its installer, and written anew with each update.
set -eu
home="$HOME/.open-maker"

case "$(uname -s)" in
  Darwin) computer=Mac settings="Library/Application Support/Open Maker" bin="$HOME/.Trash" ;;
  *) computer=computer settings="${XDG_CONFIG_HOME:-.config}/open-maker" bin="${XDG_DATA_HOME:-$HOME/.local/share}/Trash" ;;
esac

point() {
  ln -sfn "$2" "$home/.$1.new"
  if [ "$computer" = Mac ]; then mv -fh "$home/.$1.new" "$home/$1"; else mv -fT "$home/.$1.new" "$home/$1"; fi
}

back() {
  [ -L "$home/previous" ] || { echo "There is no version before this one." >&2; exit 1; }
  now=$(readlink "$home/current")
  before=$(readlink "$home/previous")
  awk '$1 == "number" { print $2; exit }' "$home/$now/.release" > "$home/passed-over" # it isn't offered again
  point current "$before"
  point previous "$now"
  : > "$home/on-trial"
  echo "Back at version $(awk '$1 == "version" { print $2; exit }' "$home/current/.release")."
}

case "${1:-}" in
  update) exec /bin/sh "$home/current/install.sh" ;;
  back)
    # Check before changing either link or the update preference. Failed
    # first starts still use the automatic recovery below.
    if [ -f "$home/current/open_maker/back.py" ] && [ -L "$home/previous" ] && [ ! -f "$home/previous/open_maker/back.py" ]; then
      OPEN_MAKER_HOME="$home" OPEN_MAKER_SHARED="$home/shared" "$home/current/start" --check-back || exit 1
    fi
    back; exit 0 ;;
  remove)
    name="Open Maker (the program) $(date +%Y-%m-%d-%H%M%S)"
    if [ "$computer" = Mac ]; then
      mkdir -p "$bin" # a new account may not have one yet
      trash="$bin/$name"
    else # the desktops of Linux want a note beside it that says where it was
      mkdir -p "$bin/files" "$bin/info"
      trash="$bin/files/$name"
    fi
    mv "$home" "$trash"
    if [ "$computer" != Mac ]; then
      printf '[Trash Info]\nPath=%s\nDeletionDate=%s\n' "$(printf %s "$home" | sed 's/%/%25/g; s/ /%20/g')" "$(date +%Y-%m-%dT%H:%M:%S)" > "$bin/info/$name.trashinfo"
    fi
    if [ "$(readlink "$HOME/.local/bin/open-maker")" = "$home/open-maker" ]; then mv "$HOME/.local/bin/open-maker" "$trash/"; fi
    echo "Open Maker is in the Trash. Your designs are still in \"Open Maker\" in your home folder, and your settings in $settings."
    exit 0 ;;
esac

# A new version has drawn something before it came here. Should it still not start, the next try takes the one before it.
# `on-trial` says how far it is, and Open Maker empties it as soon as it runs.
case "${1:-}" in
  '' | --port | --no-browser | --designs | --settings)
    case "$(cat "$home/on-trial" 2>/dev/null)" in
      new) echo begun > "$home/on-trial" ;;
      begun)
        if [ -L "$home/previous" ]; then
          echo "Version $(awk '$1 == "version" { print $2; exit }' "$home/current/.release") did not start on this $computer. Your designs are as they were."
          back
        fi ;;
    esac ;;
esac

export OPEN_MAKER_HOME="$home" OPEN_MAKER_SHARED="$home/shared"
exec "$home/current/start" "$@"
COMMAND
  chmod +x "$home/.open-maker.new"
  mv -f "$home/.open-maker.new" "$home/open-maker"
  mkdir -p "$HOME/.local/bin"
  if [ -L "$HOME/.local/bin/open-maker" ] || [ ! -e "$HOME/.local/bin/open-maker" ]; then
    ln -sfn "$home/open-maker" "$HOME/.local/bin/open-maker"
  fi
}

main "$@"
