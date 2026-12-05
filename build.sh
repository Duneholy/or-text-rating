#!/bin/bash
set -euo pipefail

project="$(cd "$(dirname "$0")" && pwd)"
bundle="$project/dist/OR Rating.app"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
swiftc -module-cache-path "$project/dist/.swift-cache" -target "$(uname -m)-apple-macos13.0" -O "$project/main.swift" -o "$bundle/Contents/MacOS/ORRating"
iconset="$project/dist/ORRating.iconset"
mkdir -p "$iconset"
swiftc -module-cache-path "$project/dist/.swift-cache" "$project/icon.swift" -o "$project/dist/draw-icon"
"$project/dist/draw-icon" "$iconset"
iconutil -c icns "$iconset" -o "$bundle/Contents/Resources/ORRating.icns"
cp "$project/Info.plist" "$bundle/Contents/Info.plist"
cp "$project/benchmark-seed.json" "$bundle/Contents/Resources/benchmark-seed.json"
cp "$project/rating.py" "$bundle/Contents/Resources/rating.py"
codesign --force --sign - "$bundle"
codesign --verify --strict "$bundle"
printf '%s\n' "$bundle"
