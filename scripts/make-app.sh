#!/bin/zsh
# Builds "Screen Tutor.app", a Mac app that opens the library window.
#
#   scripts/make-app.sh             -> dist/Screen Tutor.app, self-contained: its own Python 3.12 and every
#                                      dependency (the versions of uv.lock) inside the bundle, ~1.2 GB
#   scripts/make-app.sh --install   -> the same, then copied to /Applications
#   scripts/make-app.sh --dev       -> a small app that runs this checkout's .venv instead (for development)
#
# Still needed on the Mac: Claude Code (the `claude` command, signed in). The speech models are
# downloaded on first use, as with the command line.
set -euo pipefail

repo=${0:A:h:h}
app="$repo/dist/Screen Tutor.app"
dev=false install=false
for arg in "$@"; do
  case $arg in
    --dev) dev=true ;;
    --install) install=true ;;
    *) echo "unknown option $arg" >&2; exit 2 ;;
  esac
done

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
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>LSApplicationCategoryType</key><string>public.app-category.education</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Screen Tutor listens while you hold the talk key, to understand your question.</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>Screen Tutor asks you a question in a small dialog when no microphone is available.</string>
</dict>
</plist>
PLIST

if $dev; then
  python="$repo/.venv/bin/python"
  [[ -x $python ]] || { echo "Run 'uv sync --extra all' in $repo first." >&2; exit 1; }
  launch_python="$python"
  workdir="$repo"
else
  # A relocatable CPython (python-build-standalone, managed by uv), copied into the bundle
  uv python install 3.12 >/dev/null
  managed=$(uv python find 3.12 --managed-python)
  home=${managed:A:h:h}
  echo "Bundling Python from $home"
  ditto "$home" "$app/Contents/Resources/python"
  bundled="$app/Contents/Resources/python/bin/python3.12"
  # The exact versions of uv.lock, then the app itself (not editable)
  reqs=$(mktemp)
  (cd "$repo" && uv export --frozen --no-dev --extra all --no-emit-project --no-hashes -o "$reqs" >/dev/null)
  uv pip install --quiet --python "$bundled" --break-system-packages -r "$reqs"
  uv pip install --quiet --python "$bundled" --break-system-packages --no-deps "$repo"
  find "$app/Contents/Resources/python" -name "__pycache__" -prune -exec rm -rf {} +
  "$bundled" -m compileall -q "$app/Contents/Resources/python/lib/python3.12/site-packages/screen_tutor"
  launch_python='$here/Resources/python/bin/python3.12'
  workdir='$HOME'
fi

# A login shell, so the app finds the claude command like Terminal does.
cat > "$app/Contents/MacOS/screen-tutor" <<LAUNCHER
#!/bin/zsh -l
here="\${0:A:h:h}"
cd "$workdir"
exec "$launch_python" -m screen_tutor.app
LAUNCHER
chmod +x "$app/Contents/MacOS/screen-tutor"
codesign --force --deep --sign - "$app" 2>/dev/null || codesign --force --sign - "$app"

echo "Built $app ($(du -sh "$app" | cut -f1))"
if $install; then
  rm -rf "/Applications/Screen Tutor.app"
  ditto "$app" "/Applications/Screen Tutor.app"
  echo "Installed /Applications/Screen Tutor.app"
fi
