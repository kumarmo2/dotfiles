"""Run using: kitty +runpy 'import runpy; runpy.run_path("kitty/tests/test_tab_bar.py", run_name="__main__")'"""

import importlib.util
import unittest
import subprocess
from tempfile import TemporaryDirectory
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import kitty.tab_bar as native
from kitty.config import load_config
from kitty.fast_data_types import Screen

KITTY_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gruvbox_tab_bar", KITTY_DIR / "tab_bar.py")
bar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bar)


def draw_data():
    opts = load_config(str(KITTY_DIR / "kitty.conf"))
    return native.DrawData(
        leading_spaces=0, sep=" ", trailing_spaces=0, bell_on_tab="", alpha=opts.tab_fade,
        active_fg=opts.active_tab_foreground, active_bg=opts.active_tab_background,
        inactive_fg=opts.inactive_tab_foreground, inactive_bg=opts.inactive_tab_background,
        default_bg=opts.tab_bar_background, title_template=opts.tab_title_template,
        active_title_template=None, tab_activity_symbol="", powerline_style="slanted",
        tab_bar_edge="bottom", max_tab_title_length=32, max_tab_title_lines=1,
        wrap_width=0, os_window_id=1,
    )


class TabBarDrawingTests(unittest.TestCase):
    def setUp(self):
        self.clock = "2026-10-26 12:34"
        self.data = draw_data()
        self.tab = native.TabBarData("shell", is_active=True, tab_id=1)
        self.extra = native.ExtraData()
        boss = SimpleNamespace(mappings=SimpleNamespace(current_keyboard_mode_name=""))
        patches = (
            patch.object(bar, "clock_text", return_value=self.clock),
            patch.object(bar, "battery_text", return_value=""),
            patch.object(bar, "_ensure_clock_timer"),
            patch.object(native, "get_boss", return_value=boss),
            patch.object(native, "load_custom_draw_title", return_value=""),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def draw(self, columns=80, before=0, max_length=32, is_last=True, tab=None):
        screen = Screen(None, 1, columns, 0)
        screen.cursor.x = before
        tab = tab or self.tab
        screen.cursor.fg = native.as_rgb(self.data.tab_fg(tab))
        screen.cursor.bg = native.as_rgb(self.data.tab_bg(tab))
        end = bar.draw_tab(self.data, screen, tab, before, max_length, 1, is_last, self.extra)
        return screen, end

    def test_clock_is_right_aligned_and_survives_final_erase(self):
        screen, end = self.draw()
        screen.erase_in_line(0, False)
        line = str(screen.line(0))
        self.assertTrue(line.lstrip().startswith("1: shell "), line)
        clock_start = screen.columns - len(self.clock) - 1
        self.assertEqual(line[clock_start:clock_start + len(self.clock)], self.clock)
        self.assertLess(end, clock_start)

    def test_battery_and_clock_are_right_aligned(self):
        with patch.object(bar, "battery_text", return_value="\uf241 76%"):
            screen, end = self.draw()
        screen.erase_in_line(0, False)
        text = f"\uf241 76%  │  {self.clock}"
        line = str(screen.line(0))
        self.assertIn(text, line)
        self.assertEqual(screen.cursor.x, screen.columns - 1)
        self.assertLess(end, line.index("76%"))

    def test_tabs_use_native_fade_with_gruvbox_colors(self):
        with patch.object(bar, "draw_tab_with_fade", wraps=native.draw_tab_with_fade) as renderer:
            screen, _ = self.draw()
        renderer.assert_called_once()
        self.assertEqual(tuple(self.data.alpha), (0.25, 0.5, 0.75, 1.0))
        self.assertEqual(int(self.data.active_bg), 0xd8a657)
        self.assertTrue(str(screen.line(0)).startswith(" " * len(self.data.alpha)))

    def test_long_title_does_not_overwrite_clock(self):
        screen, end = self.draw(tab=self.tab._replace(title="x" * 100))
        line = str(screen.line(0))
        self.assertIn(self.clock, line)
        self.assertLess(end, line.index(self.clock))

    def test_zoom_marker_is_preserved(self):
        tab = self.tab._replace(layout_name="stack", num_window_groups=2)
        screen, _ = self.draw(tab=tab)
        self.assertIn("[ZOOM]", str(screen.line(0)))
        self.assertIn(self.clock, str(screen.line(0)))

    def test_clock_is_hidden_when_too_narrow_or_crowded(self):
        for columns, before in ((20, 0), (28, 0), (80, 64)):
            with self.subTest(columns=columns, before=before):
                screen, _ = self.draw(columns=columns, before=before, max_length=10)
                self.assertNotIn(self.clock, str(screen.line(0)))

    def test_measurement_and_non_last_tabs_do_not_draw_clock(self):
        screen, _ = self.draw(is_last=False)
        self.assertNotIn(self.clock, str(screen.line(0)))
        bar._ensure_clock_timer.reset_mock()
        self.extra.for_layout = True
        screen, _ = self.draw()
        self.assertNotIn(self.clock, str(screen.line(0)))
        bar._ensure_clock_timer.assert_not_called()


class ClockTimerTests(unittest.TestCase):
    def setUp(self):
        bar._timer_started = False
        self.boss = SimpleNamespace(all_tab_managers=[Mock(), Mock()])
        patches = (
            patch.object(bar, "get_boss", return_value=self.boss),
            patch.object(bar, "add_timer", return_value=17),
            patch.object(bar, "remove_timer"),
            patch.object(bar, "_next_minute_delay", return_value=10.05),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def test_timer_starts_once_per_module(self):
        bar._ensure_clock_timer()
        bar._ensure_clock_timer()
        bar.add_timer.assert_called_once_with(bar._refresh_clock, 10.05, False)
        self.assertEqual(getattr(self.boss, bar._TIMER_ATTRIBUTE), 17)

    def test_reload_replaces_previous_timer(self):
        setattr(self.boss, bar._TIMER_ATTRIBUTE, 9)
        bar._ensure_clock_timer()
        bar.remove_timer.assert_called_once_with(9)
        self.assertEqual(getattr(self.boss, bar._TIMER_ATTRIBUTE), 17)

    def test_tick_refreshes_all_windows_and_rearms_timer(self):
        setattr(self.boss, bar._TIMER_ATTRIBUTE, 9)
        bar._refresh_clock(9)
        for manager in self.boss.all_tab_managers:
            manager.mark_tab_bar_dirty.assert_called_once_with()
        bar.add_timer.assert_called_once_with(bar._refresh_clock, 10.05, False)
        self.assertEqual(getattr(self.boss, bar._TIMER_ATTRIBUTE), 17)

    def test_stale_timer_does_nothing(self):
        setattr(self.boss, bar._TIMER_ATTRIBUTE, 9)
        bar._refresh_clock(8)
        bar.add_timer.assert_not_called()
        for manager in self.boss.all_tab_managers:
            manager.mark_tab_bar_dirty.assert_not_called()

    def test_start_waits_until_boss_exists(self):
        bar.get_boss.return_value = None
        bar._ensure_clock_timer()
        self.assertFalse(bar._timer_started)
        bar.add_timer.assert_not_called()


class BatteryTests(unittest.TestCase):
    def test_linux_ignores_peripherals_and_reads_system_battery(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name, scope, capacity in (("mouse", "Device", "90"), ("BAT0", "System", "76")):
                supply = root / name
                supply.mkdir()
                for key, value in {"type": "Battery", "scope": scope, "capacity": capacity, "status": "Charging"}.items():
                    (supply / key).write_text(value)
            with patch.object(bar.sys, "platform", "linux"), patch.object(bar, "Path", return_value=root):
                self.assertEqual(bar._battery_reading(), (76, True))
                (root / "BAT0" / "present").write_text("0")
                self.assertIsNone(bar._battery_reading())
                (root / "BAT0" / "present").write_text("1")
                (root / "BAT0" / "capacity").write_text("invalid")
                self.assertIsNone(bar._battery_reading())

    def test_linux_desktop_has_no_indicator(self):
        with TemporaryDirectory() as directory:
            with patch.object(bar.sys, "platform", "linux"), patch.object(bar, "Path", return_value=Path(directory)):
                self.assertIsNone(bar._battery_reading())

    def test_macos_internal_battery_and_desktop(self):
        with patch.object(bar.sys, "platform", "darwin"), patch.object(bar.subprocess, "run") as run:
            for status, charging in (("charging", True), ("discharging", False), ("charged", False)):
                run.return_value.stdout = f"Now drawing from 'AC Power'\n -InternalBattery-0 (id=123)\t76%; {status}; 1:00 remaining\n"
                self.assertEqual(bar._battery_reading(), (76, charging))
            run.return_value.stdout = "Now drawing from 'AC Power'\n"
            self.assertIsNone(bar._battery_reading())
            run.side_effect = subprocess.TimeoutExpired("pmset", 1)
            self.assertIsNone(bar._battery_reading())

    def test_formatting_and_cache(self):
        with patch.object(bar, "_battery_cache", (float("-inf"), "")), patch.object(bar, "monotonic", return_value=100) as clock, patch.object(bar, "_battery_reading", return_value=(76, False)) as reading:
            self.assertEqual(bar.battery_text(), "\uf241 76%")
            self.assertEqual(bar.battery_text(), "\uf241 76%")
            reading.assert_called_once()
            clock.return_value = 131
            reading.return_value = (25, True)
            self.assertEqual(bar.battery_text(), "\uf0e7 25%")
            clock.return_value = 162
            reading.return_value = None
            self.assertEqual(bar.battery_text(), "")


class ClockFormattingTests(unittest.TestCase):
    def test_local_date_and_next_minute_boundary(self):
        with patch.object(bar, "datetime") as mocked:
            mocked.now.return_value = datetime(2026, 10, 26, 12, 34, 59, 500000)
            self.assertEqual(bar.clock_text(), "2026-10-26 12:34")
            self.assertAlmostEqual(bar._next_minute_delay(), 0.55)


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)
