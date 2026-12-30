#!/bin/bash
# On macOS with Xcode. No Apple account credentials or Android data needed.
set -euo pipefail
cd "$(dirname "$0")"
test $# = 1 && test -n "$1" && test ! -e "$1" || {
  echo "Pass a new build directory" >&2
  exit 2
}
mkdir -p "$1"
out=$(cd "$1" && pwd)
xcodebuild -version
plutil -lint J72Check.xcodeproj/project.pbxproj
xcrun --sdk macosx swiftc -parse-as-library BundleCheck.swift Tests/CheckTests.swift -o "$out/test-reader"
"$out/test-reader"
xcodebuild -project J72Check.xcodeproj -target J72Check -configuration Release \
  -sdk iphoneos ARCHS=arm64 ONLY_ACTIVE_ARCH=NO CODE_SIGNING_ALLOWED=NO \
  SYMROOT="$out/products" OBJROOT="$out/objects" build
app="$out/products/Release-iphoneos/J72Check.app"
test -x "$app/J72Check"
plutil -lint "$app/Info.plist"
test "$(plutil -extract MinimumOSVersion raw -o - "$app/Info.plist")" = 16.0
test "$(plutil -extract UIDeviceFamily.0 raw -o - "$app/Info.plist")" = 2
test "$(plutil -extract CFBundleIdentifier raw -o - "$app/Info.plist")" = org.j72t.h4check
[[ "$(xcrun lipo -archs "$app/J72Check")" == arm64 ]]
test ! -e "$app/embedded.mobileprovision"
mkdir "$out/Payload"
cp -R "$app" "$out/Payload/"
cd "$out"
zip -qry J72Check-unsigned.ipa Payload
unzip -tq J72Check-unsigned.ipa
shasum -a 256 J72Check-unsigned.ipa > J72Check-unsigned.ipa.sha256
echo 'Verified unsigned ARM64 iPad package. File verification only.'
