#!/bin/bash
# Builds Hatch, puts it in Applications and opens it. Run: bash build.sh
# It installs Rust in your home folder if it is missing. No password, no changes to the system.
set -eo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; VER="$(awk -F'"' '/^version/{print $2; exit}' "$HERE/src-tauri/Cargo.toml")"; OUT="$HERE/dist/Hatch-$VER.dmg"; WORK="$HOME/Library/Caches/SSHClient-build"; LOG="$HERE/build.log"
mkdir -p "$WORK" "$HERE/dist"; : > "$LOG"
say() { echo "$1" | tee -a "$LOG"; }
trap 'say "FAILED. The details are in build.log next to this script."; tail -15 "$LOG"' ERR
say "macOS $(sw_vers -productVersion), $(uname -m), $(df -h / | awk 'NR==2{print $4}') free, managed: $(profiles status -type enrollment 2>/dev/null | awk -F': ' '/MDM/{print $2}')"
[ "$(uname -m)" = arm64 ] || { say "This build is for Apple Silicon Macs."; exit 1; }
xcode-select -p >/dev/null 2>&1 || { say "Apple's Command Line Tools are missing. Run: xcode-select --install"; exit 1; }
say "Tools: $(xcode-select -p), SDK $(xcrun --show-sdk-version 2>/dev/null)"
export PATH="$HOME/.cargo/bin:$PATH" MACOSX_DEPLOYMENT_TARGET=13.0 CARGO_TARGET_DIR="$WORK/target"
if ! command -v cargo >/dev/null; then say "1/4 Installing Rust (about 2 minutes)"; curl --proto '=https' --tlsv1.2 -fsSL https://sh.rustup.rs -o "$WORK/rustup.sh"; sh "$WORK/rustup.sh" -y --profile minimal --no-modify-path >> "$LOG" 2>&1; else say "1/4 Rust is here"; fi
say "$(rustc --version)"
say "2/4 Building the app (5 to 10 minutes the first time)"
cd "$HERE/src-tauri"; cargo build --release --locked --bin sshclient 2>&1 | tee -a "$LOG" | grep -E "^(error|warning: unused)|Finished|Compiling sshclient" || true
[ -x "$CARGO_TARGET_DIR/release/sshclient" ] && grep -q "Finished" "$LOG"
# kubectl goes inside the app, so the Kubernetes screen needs nothing installed. Version and checksums are pinned.
KV=v1.38.0; KSHA=6a684d35df8804a63611144380b918cbcc0874a316f0c41917fbb1c167b2b978; LSHA=cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30
fetch() { [ "$(shasum -a 256 "$2" 2>/dev/null | cut -d' ' -f1)" = "$3" ] || { curl --proto '=https' --tlsv1.2 -fsSL "$1" -o "$2" && [ "$(shasum -a 256 "$2" | cut -d' ' -f1)" = "$3" ]; }; }
say "Getting kubectl $KV (58 MB, the first time only)"; fetch "https://dl.k8s.io/release/$KV/bin/darwin/arm64/kubectl" "$WORK/kubectl-$KV" "$KSHA"; fetch "https://raw.githubusercontent.com/kubernetes/kubernetes/$KV/LICENSE" "$WORK/kubectl-LICENSE-$KV" "$LSHA"
say "3/4 Making Hatch.app"
APP="$WORK/disk/Hatch.app"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$CARGO_TARGET_DIR/release/sshclient" "$APP/Contents/MacOS/Hatch"; cp icons/icon.icns "$APP/Contents/Resources/icon.icns"; cp App-Info.plist "$APP/Contents/Info.plist"; plutil -replace CFBundleShortVersionString -string "$VER" "$APP/Contents/Info.plist"; plutil -replace CFBundleVersion -string "$(date +%Y%m%d%H%M)" "$APP/Contents/Info.plist"; plutil -lint "$APP/Contents/Info.plist" >> "$LOG"
cp "$WORK/kubectl-$KV" "$APP/Contents/MacOS/kubectl"; chmod 755 "$APP/Contents/MacOS/kubectl"; cp "$WORK/kubectl-LICENSE-$KV" "$APP/Contents/Resources/kubectl-LICENSE.txt"
ID="$(security find-identity -v -p codesigning 2>/dev/null | awk -F'"' '/Apple Development/{print $2; exit}')"
codesign --force --sign "${ID:--}" "$APP/Contents/MacOS/kubectl" >> "$LOG" 2>&1; codesign --force --sign "${ID:--}" "$APP" >> "$LOG" 2>&1; codesign --verify --strict "$APP"; say "Signed: ${ID:-for this Mac only}. Size: $(du -sh "$APP" | cut -f1)"
[ -e "$WORK/disk/Applications" ] || ln -s /Applications "$WORK/disk/Applications"
say "4/4 Making the installer"
hdiutil create -volname Hatch -srcfolder "$WORK/disk" -ov -format UDZO "$OUT" >> "$LOG" 2>&1
[ -z "$CI" ] || { say "DONE. $OUT"; exit 0; }
if pgrep -x Hatch >/dev/null || pgrep -x SSHClient >/dev/null; then say "Built version $VER, but the app is open. Quit it, then drag the new one from the window that opens."; open "$OUT"; exit 0; fi
TO=/Applications; [ -w "$TO" ] || { TO="$HOME/Applications"; mkdir -p "$TO"; }
ditto "$APP" "$TO/Hatch.new.app"
if [ -e "$TO/Hatch.app" ]; then mv "$TO/Hatch.app" "$HOME/.Trash/Hatch $(date +%H%M%S).app"; fi
mv "$TO/Hatch.new.app" "$TO/Hatch.app"
# The app was called SSHClient before. Two copies would share the same data.
if [ -e "$TO/SSHClient.app" ]; then mv "$TO/SSHClient.app" "$HOME/.Trash/SSHClient $(date +%H%M%S).app"; fi
say "DONE. Hatch $VER is in $TO. The installer for sharing is in dist."; open "$TO/Hatch.app"
