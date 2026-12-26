#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

APP="RadialFirstAid.app"
mkdir -p .build/bin .build/module-cache "$APP/Contents/MacOS" "$APP/Contents/Resources"
export CLANG_MODULE_CACHE_PATH="$PWD/.build/module-cache"

export MACOSX_DEPLOYMENT_TARGET=13.0
swiftc -target "$(uname -m)-apple-macosx13.0" -O -swift-version 5 -module-cache-path "$PWD/.build/module-cache" \
  -framework AppKit -framework Carbon \
  Sources/RadialApp.swift -o "$APP/Contents/MacOS/RadialFirstAid"

cp Resources/RadialInfo.plist "$APP/Contents/Info.plist"
RES="$APP/Contents/Resources"
mkdir -p .build/AppIcon.iconset
swift -module-cache-path "$PWD/.build/module-cache" Sources/AppIcon.swift .build/AppIcon.iconset
iconutil -c icns .build/AppIcon.iconset -o "$RES/AppIcon.icns"
if [[ -x dist/worker_bin ]]; then
  cp dist/worker_bin "$RES/worker_bin"
else
  mkdir -p "$RES/app" "$RES/core"
  cp worker.py "$RES/"
  cp app/*.py "$RES/app/"
  cp core/*.py "$RES/core/"
fi
codesign --force --deep --sign - "$APP" >/dev/null
codesign --verify --deep --strict "$APP"
echo "built: $PWD/$APP"
