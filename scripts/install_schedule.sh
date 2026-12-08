#!/usr/bin/env bash
# Runs JobPilot automatically on this Mac at 07:37 and 19:07 every day.
# If the Mac is asleep at that time, macOS runs it as soon as it wakes up.
#   Install:    bash scripts/install_schedule.sh
#   Uninstall:  bash scripts/install_schedule.sh --uninstall
#   Log:        tail -f logs/jobpilot.log
set -euo pipefail
cd "$(dirname "$0")/.."
DIR="$(pwd)"
LABEL="com.aftabsayyed.jobpilot"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ "${1:-}" = "--uninstall" ]; then
  launchctl unload "$PLIST" 2>/dev/null || true
  rm -f "$PLIST"
  echo "JobPilot schedule removed."
  exit 0
fi

[ -x "$DIR/.venv/bin/python" ] || { echo "Run 'bash scripts/first_run.sh' first (no .venv found)."; exit 1; }
mkdir -p "$DIR/logs" "$HOME/Library/LaunchAgents"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>ProgramArguments</key>
  <array>
    <string>$DIR/.venv/bin/python</string><string>-m</string><string>jobpilot.main</string>
  </array>
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>37</integer></dict>
    <dict><key>Hour</key><integer>19</integer><key>Minute</key><integer>7</integer></dict>
  </array>
  <key>StandardOutPath</key><string>$DIR/logs/jobpilot.log</string>
  <key>StandardErrorPath</key><string>$DIR/logs/jobpilot.log</string>
</dict>
</plist>
EOF

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "JobPilot will run daily at 07:37 and 19:07 (Mac time)."
echo "Log: $DIR/logs/jobpilot.log"
