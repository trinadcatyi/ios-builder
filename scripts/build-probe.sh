#!/usr/bin/env bash
set -euo pipefail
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
  -isysroot "$SDK" -fobjc-arc -Os -framework UIKit -framework Foundation \
  Probe/main.m -o "$APP/IPAProbe"
if codesign --display "$APP/IPAProbe" >/dev/null 2>&1; then
  codesign --remove-signature "$APP/IPAProbe"
fi
chmod 755 "$APP/IPAProbe"
xcrun lipo "$APP/IPAProbe" -verify_arch arm64
xcrun vtool -show-build "$APP/IPAProbe" | tee "$STAGE/build-metadata.txt"
grep -Eq 'platform[[:space:]]+IOS[[:space:]]* "$STAGE/build-metadata.txt"
rm -f "$ROOT/dist/IPAProbe.ipa"
(cd "$STAGE" && /usr/bin/zip -qry "$ROOT/dist/IPAProbe.ipa" Payload)
unzip -t "$ROOT/dist/IPAProbe.ipa"
(cd "$ROOT/dist" && shasum -a 256 IPAProbe.ipa > IPAProbe.ipa.sha256)
echo "Unsigned ARM64 device IPA packaged."
 "$STAGE/build-metadata.txt"
rm -f "$ROOT/dist/IPAProbe.ipa"
(cd "$STAGE" && /usr/bin/zip -qry "$ROOT/dist/IPAProbe.ipa" Payload)
unzip -t "$ROOT/dist/IPAProbe.ipa"
(cd "$ROOT/dist" && shasum -a 256 IPAProbe.ipa > IPAProbe.ipa.sha256)
echo "Unsigned ARM64 device IPA packaged."
