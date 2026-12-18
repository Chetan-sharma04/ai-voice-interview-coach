#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$SCRIPT_DIR/InterviewCopilotAudioHelper.app"
MACOS_DIR="$APP_DIR/Contents/MacOS"
PLIST_PATH="$APP_DIR/Contents/Info.plist"
BIN_PATH="$MACOS_DIR/macos-audio-helper"
STANDALONE_BIN="$SCRIPT_DIR/macos-audio-helper"

mkdir -p "$MACOS_DIR"

swiftc -O "$SCRIPT_DIR/macos-audio-helper.swift" \
  -o "$BIN_PATH" \
  -framework AVFoundation \
  -framework CoreAudio \
  -framework AudioToolbox \
  -framework CoreGraphics \
  -framework CoreMedia \
  -framework ScreenCaptureKit

cp "$BIN_PATH" "$STANDALONE_BIN"

cat > "$PLIST_PATH" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>en</string>
  <key>CFBundleExecutable</key>
  <string>macos-audio-helper</string>
  <key>CFBundleIdentifier</key>
  <string>com.interviewcopilot.audiohelper</string>
  <key>CFBundleName</key>
  <string>InterviewCopilotAudioHelper</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>0.1.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSBackgroundOnly</key>
  <true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Interview Copilot captures microphone audio locally in memory for live transcription when explicitly started by you.</string>
  <key>NSAudioCaptureUsageDescription</key>
  <string>Interview Copilot captures system audio locally in memory for live interviewer transcription on macOS 14.2+ when explicitly started by you.</string>
  <key>NSScreenCaptureUsageDescription</key>
  <string>Interview Copilot uses macOS Screen and System Audio Recording permission only when system audio capture is explicitly enabled by you.</string>
</dict>
</plist>
EOF

# Ad-hoc sign the helper app bundle so macOS TCC recognizes bundle identity & Info.plist usage descriptions
codesign --force --deep --sign - "$APP_DIR"
