#!/bin/bash
# Battery indicator for sketchybar
SKETCHYBAR="${SKETCHYBAR:-/run/current-system/sw/bin/sketchybar}"

PERCENTAGE=$(pmset -g batt 2>/dev/null | grep -Eo '[0-9]+%' | tr -d '%')
CHARGING=$(pmset -g batt 2>/dev/null | grep 'AC Power' >/dev/null && echo "charging" || echo "")

if [ -z "$PERCENTAGE" ]; then
  echo " ?"
  exit 0
fi

if [ "$CHARGING" = "charging" ]; then
  ICON=""
elif [ "$PERCENTAGE" -ge 80 ]; then
  ICON=""
elif [ "$PERCENTAGE" -ge 60 ]; then
  ICON=""
elif [ "$PERCENTAGE" -ge 40 ]; then
  ICON=""
elif [ "$PERCENTAGE" -ge 20 ]; then
  ICON=""
else
  ICON=""
fi

$SKETCHYBAR --set battery icon="$ICON" label="${PERCENTAGE}%"
