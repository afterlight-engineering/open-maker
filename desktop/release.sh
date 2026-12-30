#!/bin/sh
# Make the app of a release. tools/release.py calls it, with the folder that the signed release lies in. The app gets that release
# inside, and its disk image is put beside it.
set -eu
to=$(cd "$1" && pwd -P)
cd "$(dirname "$0")"
npm ci --ignore-scripts --no-audit --no-fund --loglevel=error
node node_modules/electron/install.js
OPEN_MAKER_RELEASE=1 OPEN_MAKER_SIGNED="$to" OPEN_MAKER_IMAGE_IN="$to" npm run --silent mac
