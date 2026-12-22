#!/bin/sh
# Draw the app icon with the app's own logo code. Usage: app/scripts/make_icon.sh [output.icns]
set -eu
cd "$(dirname "$0")/.."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp scripts/make_icon.swift "$TMP/main.swift"
swiftc -o "$TMP/make_icon" Sources/QwenFallApp/Logo.swift "$TMP/main.swift"
"$TMP/make_icon" "${1:-Resources/AppIcon.icns}"
