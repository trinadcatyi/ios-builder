#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
ROOT="$PWD"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APP="$STAGE/Payload/IPAProbe.app"
mkdir -p "$APP" "$ROOT/dist"
SDK="$(xcrun --sdk iphoneos --show-sdk-path)"
xcodebuild -version
echo "iPhoneOS SDK: $(xcrun --sdk iphoneos --show-sdk-version)"
/usr/bin/plutil -lint Probe/Info.plist
cp Probe/Info.plist "$APP/Info.plist"
xcrun --sdk iphoneos clang -arch arm64 -miphoneos-version-min=15.0 \
  -isysroot "$SDK" -fobjc-arc -Os -g0 -framework UIKit -framework Foundation \
  Probe/main.m -o "$APP/IPAProbe"
# Strip local/debug symbols before producing the unsigned device executable.
xcrun strip -S -x "$APP/IPAProbe"
if codesign --display "$APP/IPAProbe" >/dev/null 2>&1; then
  codesign --remove-signature "$APP/IPAProbe"
fi
if codesign --display "$APP/IPAProbe" >/dev/null 2>&1; then
  echo "Unexpected remaining signature." >&2; exit 1
fi
chmod 755 "$APP/IPAProbe"
xcrun lipo "$APP/IPAProbe" -verify_arch arm64
xcrun vtool -show-build "$APP/IPAProbe" | tee "$STAGE/build-metadata.txt"
grep -Eq '^[[:space:]]*platform[[:space:]]+IOS[[:space:]]*$' "$STAGE/build-metadata.txt"
rm -f "$ROOT/dist/IPAProbe.ipa"
(cd "$STAGE" && /usr/bin/zip -qry "$ROOT/dist/IPAProbe.ipa" Payload)
test -s "$ROOT/dist/IPAProbe.ipa"
unzip -t "$ROOT/dist/IPAProbe.ipa"
(cd "$ROOT/dist" && shasum -a 256 IPAProbe.ipa > IPAProbe.ipa.sha256)
echo "Unsigned ARM64 device IPA packaged."
