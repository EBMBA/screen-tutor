#!/bin/zsh
# Builds "Screen Tutor.app": a double-clickable Mac app that opens the library window.
# It runs this checkout's environment, so keep the folder where it is (or rebuild after moving it).
#
#   scripts/make-app.sh            -> dist/Screen Tutor.app
#   scripts/make-app.sh --install  -> also copies it to /Applications
set -euo pipefail

repo=${0:A:h:h}
app="$repo/dist/Screen Tutor.app"
python="$repo/.venv/bin/python"

[[ -x $python ]] || { echo "Run 'uv sync' in $repo first." >&2; exit 1; }

rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"

# App icon from the brand icon
iconset=$(mktemp -d)/AppIcon.iconset
mkdir -p "$iconset"
for size in 16 32 128 256 512; do
  sips -z $size $size "$repo/assets/share/icon.png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
  double=$((size * 2))
  (( double <= 512 )) && sips -z $double $double "$repo/assets/share/icon.png" \
    --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/AppIcon.icns"

version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$repo/pyproject.toml" | head -1)
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Screen Tutor</string>
  <key>CFBundleDisplayName</key><string>Screen Tutor</string>
  <key>CFBundleIdentifier</key><string>io.github.ebmba.screen-tutor</string>
  <key>CFBundleExecutable</key><string>screen-tutor</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.education</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Screen Tutor listens while you hold the talk key, to understand your question.</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>Screen Tutor asks you a question in a small dialog when no microphone is available.</string>
</dict>
</plist>
PLIST

# A login shell, so the app finds the claude command like Terminal does.
cat > "$app/Contents/MacOS/screen-tutor" <<LAUNCHER
#!/bin/zsh -l
cd "$repo"
exec "$python" -m screen_tutor.app
LAUNCHER
chmod +x "$app/Contents/MacOS/screen-tutor"
codesign --force --sign - "$app" 2>/dev/null || true

echo "Built $app"
if [[ ${1:-} == --install ]]; then
  rm -rf "/Applications/Screen Tutor.app"
  cp -R "$app" /Applications/
  echo "Installed /Applications/Screen Tutor.app"
fi
