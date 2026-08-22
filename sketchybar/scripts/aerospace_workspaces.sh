#!/bin/bash
# Updates AeroSpace workspace indicators in sketchybar
# Called by sketchybar on aerospace_workspace_change event
# Also called with "init" arg for initial state

SKETCHYBAR="${SKETCHYBAR:-/run/current-system/sw/bin/sketchybar}"
AEROSPACE="${AEROSPACE:-/run/current-system/sw/bin/aerospace}"

WORKSPACE_ID="$1"
FOCUSED=$($AEROSPACE list-workspaces --focused 2>/dev/null)

if [ "$WORKSPACE_ID" = "init" ]; then
  # Initial draw: highlight focused workspace, dim others
  for i in $(seq 1 10); do
    if [ "$i" = "$FOCUSED" ]; then
      $SKETCHYBAR --set "workspace_$i" \
        label.color=0xff181818 \
        background.color=0xffa8cc8c
    else
      $SKETCHYBAR --set "workspace_$i" \
        label.color=0xffe0e0e0 \
        background.color=0x00000000
    fi
  done
else
  # Single workspace update triggered by event
  for i in $(seq 1 10); do
    if [ "$i" = "$FOCUSED" ]; then
      $SKETCHYBAR --set "workspace_$i" \
        label.color=0xff181818 \
        background.color=0xffa8cc8c
    else
      $SKETCHYBAR --set "workspace_$i" \
        label.color=0xffe0e0e0 \
        background.color=0x00000000
    fi
  done
fi
