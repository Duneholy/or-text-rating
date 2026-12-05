#!/bin/bash
set -euo pipefail

project="$(cd "$(dirname "$0")" && pwd)"
"$project/build.sh"
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT

ditto "$project/dist/OR Rating.app" "$stage/OR Rating.app"
ln -s /Applications "$stage/Applications"
hdiutil create -ov -fs HFS+ -format UDZO -volname "OR Rating" -srcfolder "$stage" \
    "$project/dist/OR-Rating-macOS-$(uname -m).dmg"
hdiutil verify "$project/dist/OR-Rating-macOS-$(uname -m).dmg"
