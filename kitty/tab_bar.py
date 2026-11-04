"""Gruvbox tabs with a right-aligned local date and clock.

Reuse Kitty's native fade renderer so tab colors, titles, zoom markers, and
clickable tab extents stay consistent with kitty.conf. Hide the clock if
there isn't enough space rather than overwriting tabs.
"""

from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic

from kitty.fast_data_types import Screen, add_timer, get_boss, remove_timer, wcswidth
from kitty.tab_bar import (
    DrawData,
    ExtraData,
    TabBarData,
    as_rgb,
    draw_tab_with_fade,
)


_TIMER_ATTRIBUTE = "_gruvbox_tab_clock_timer"
_timer_started = False
_battery_cache = (float("-inf"), "")


def _battery_reading():
    if sys.platform.startswith("linux"):
        for supply in sorted(Path("/sys/class/power_supply").glob("*")):
            try:
                if (supply / "type").read_text().strip() != "Battery":
                    continue
                if (supply / "scope").exists() and (supply / "scope").read_text().strip() == "Device":
                    continue
                if (supply / "present").exists() and (supply / "present").read_text().strip() == "0":
                    continue
                percent = int((supply / "capacity").read_text().strip())
                charging = (supply / "status").read_text().strip() == "Charging"
                return percent, charging
            except (OSError, ValueError):
                continue
    elif sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["/usr/bin/pmset", "-g", "batt"], capture_output=True,
                text=True, timeout=1, check=True,
            )
            match = re.search(r"InternalBattery[^\n]*?\b(\d+)%;\s*([^;\n]+)", result.stdout)
            if match:
                return int(match[1]), match[2].strip() == "charging"
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def battery_text() -> str:
    global _battery_cache
    now = monotonic()
    if now - _battery_cache[0] >= 30:
        reading = _battery_reading()
        text = ""
        if reading is not None:
            percent, charging = reading
            percent = max(0, min(100, percent))
            # Nerd Font battery glyphs, from empty to full.
            icon = "\uf0e7" if charging else ("\uf244", "\uf243", "\uf242", "\uf241", "\uf240")[min(4, percent // 25)]
            text = f"{icon} {percent}%"
        _battery_cache = now, text
    return _battery_cache[1]


def clock_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _next_minute_delay() -> float:
    now = datetime.now()
    return 60 - now.second - now.microsecond / 1_000_000 + 0.05


def _refresh_clock(timer_id: int) -> None:
    boss = get_boss()
    if boss is None or getattr(boss, _TIMER_ATTRIBUTE, None) != timer_id:
        return
    for manager in boss.all_tab_managers:
        manager.mark_tab_bar_dirty()
    setattr(boss, _TIMER_ATTRIBUTE, add_timer(_refresh_clock, _next_minute_delay(), False))


def _ensure_clock_timer() -> None:
    global _timer_started
    if _timer_started:
        return
    boss = get_boss()
    if boss is None:
        return
    # Reloading the config must replace our old timer, not accumulate timers.
    old_timer = getattr(boss, _TIMER_ATTRIBUTE, None)
    if old_timer is not None:
        remove_timer(old_timer)
    setattr(boss, _TIMER_ATTRIBUTE, add_timer(_refresh_clock, _next_minute_delay(), False))
    _timer_started = True


def draw_tab(
    draw_data: DrawData,
    screen: Screen,
    tab: TabBarData,
    before: int,
    max_tab_length: int,
    index: int,
    is_last: bool,
    extra_data: ExtraData,
) -> int:
    if extra_data.for_layout or draw_data.tab_bar_edge not in ("top", "bottom"):
        return draw_tab_with_fade(
            draw_data, screen, tab, before, max_tab_length, index, is_last, extra_data
        )

    _ensure_clock_timer()
    battery = battery_text()
    text = f"{battery}  │  {clock_text()}" if battery else clock_text()
    # Measure terminal cells, not codepoints: icon widths can vary.
    clock_start = screen.columns - wcswidth(text) - 1
    tab_budget = min(max_tab_length, clock_start - before - 1)
    # Allow eight cells for the native fade edges and at least four for text.
    show_clock = is_last and tab_budget >= 12
    end = draw_tab_with_fade(
        draw_data, screen, tab, before,
        tab_budget if show_clock else max_tab_length,
        index, is_last, extra_data,
    )
    if show_clock:
        screen.cursor.bold = screen.cursor.italic = False
        screen.cursor.bg = as_rgb(int(draw_data.default_bg))
        screen.cursor.fg = as_rgb(int(draw_data.active_bg))
        if screen.cursor.x < clock_start:
            screen.draw(" " * (clock_start - screen.cursor.x))
        screen.cursor.x = clock_start
        screen.draw(text)
        # Leave the cursor after the clock so Kitty's final erase preserves it.
        # Return only the tab's end, so the clock isn't a clickable tab region.
    return end
