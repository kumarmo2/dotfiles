#!/bin/bash

if [[ "$1" == "--save-region" ]]; then
  mkdir -p "$HOME/Pictures" || exit 1
  region=$(slurp) || exit 0
  output="$HOME/Pictures/screenshot-$(date +'%Y-%m-%d_%H-%M-%S-%N').png"
  if grim -g "$region" "$output"; then
    notify-send "Screenshot saved" "$output"
  else
    notify-send -u critical "Screenshot failed" "Could not save screenshot"
    exit 1
  fi
  exit 0
fi

[[ -f ~/.config/user-dirs.dirs ]] && source ~/.config/user-dirs.dirs
OUTPUT_DIR="${OMARCHY_SCREENSHOT_DIR:-${XDG_PICTURES_DIR:-$HOME/Pictures}}"

if [[ ! -d "$OUTPUT_DIR" ]]; then
  notify-send "Screenshot directory does not exist: $OUTPUT_DIR" -u critical -t 3000
  exit 1
fi

pkill slurp || hyprshot -m ${1:-region} --raw --freeze |
  satty --filename - \
    --output-filename "$OUTPUT_DIR/screenshot-$(date +'%Y-%m-%d_%H-%M-%S').png" \
    --early-exit \
    --actions-on-enter save-to-clipboard \
    --save-after-copy \
    --copy-command 'wl-copy'

