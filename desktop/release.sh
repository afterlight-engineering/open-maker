#!/bin/sh
# Make the app of a release. tools/release.py calls it, with the folder that the signed release lies in. The app gets that release
# inside, and its disk image is put beside it.
set -eu
to=$(cd "$1" && pwd -P)
cd "$(dirname "$0")"
npm ci --ignore-scripts --no-audit --no-fund --loglevel=error
node node_modules/electron/install.js
# Signed and notarized: see signed.yml. Apple's login lies in the keychain under that name.
make_app() {
  OPEN_MAKER_RELEASE=1 OPEN_MAKER_SIGNED="$to" OPEN_MAKER_IMAGE_IN="$to" APPLE_KEYCHAIN_PROFILE=open-maker npm run --silent mac-signed
}
# Once more when the connection to Apple was lost. When Apple says no, somebody has to look.
if log=$(make_app 2>&1); then
  printf '%s\n' "$log"
else
  printf '%s\n' "$log" >&2
  case "$log" in
    *Invalid*|*Rejected*) exit 1 ;;
    *'Failed to notarize via notarytool'*'timed out'*|*'Failed to notarize via notarytool'*'network connection was lost'*)
      sleep 15
      make_app ;;
    *) exit 1 ;;
  esac
fi
# A Mac has to open it without asking, or it isn't released.
app="release.noindex/mac-arm64/Open Maker.app"
xcrun stapler validate -q "$app"
spctl --assess --type execute -vv "$app" 2>&1 | tee /dev/stderr | grep -q "source=Notarized Developer ID"
