#!/bin/bash
# Volume indicator for sketchybar
SKETCHYBAR="${SKETCHYBAR:-/run/current-system/sw/bin/sketchybar}"

VOLUME=$(osascript -e 'output volume of (get volume settings)' 2>/dev/null)
MUTED=$(osascript -e 'output muted of (get volume settings)' 2>/dev/null)

if [ "$MUTED" = "true" ] || [ -z "$VOLUME" ]; then
  ICON=""
elif [ "$VOLUME" -ge 60 ]; then
  ICON=""
elif [ "$VOLUME" -ge 30 ]; then
  ICON=""
elif [ "$VOLUME" -gt 0 ]; then
  ICON=""
else
  ICON=""
fi

$SKETCHYBAR --set volume icon="$ICON" label="${VOLUME}%"
