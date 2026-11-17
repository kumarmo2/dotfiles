"""Run with Kitty's Python runtime, alongside the other tests in this directory."""

import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import kitty.session as native
from kitty.config import load_config

KITTY_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("kitty_session_manager", KITTY_DIR / "session_manager.py")
manager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manager)


def make_window(window_id=101, session="", focused=0):
    tab = SimpleNamespace(created_in_session_name=session)
    return SimpleNamespace(
        id=window_id, created_in_session_name=session, last_focused_at=focused,
        tabref=lambda: tab,
    )


def make_boss(*windows, current=""):
    return SimpleNamespace(
        window_id_map={w.id: w for w in windows}, all_windows=windows,
        all_loaded_session_names=[w.created_in_session_name for w in windows],
        active_session=current, choose_entry=Mock(), get_line=Mock(),
        active_window=next((w for w in windows if manager.window_session(w) == current), windows[0] if windows else None),
        run_kitten_with_metadata=Mock(),
        set_active_window=Mock(), show_error=Mock(), refresh_active_tab_bar=Mock(),
    )


def picker_entries(boss):
    return json.loads(boss.run_kitten_with_metadata.call_args.kwargs["input_data"])["entries"]


def picker_callback(boss):
    callbacks = boss.run_kitten_with_metadata.call_args.kwargs
    source_id = callbacks["window"].id
    def done(answer):
        callbacks["custom_callback"](answer, source_id, boss)
        callbacks["action_on_removal"](source_id, boss)
    return done


class SessionSelectionTests(unittest.TestCase):
    def test_cycle_wraps_in_both_directions(self):
        names = ["work", "dotfiles", "notes"]
        for current, step, expected in (
            ("work", 1, "dotfiles"), ("dotfiles", -1, "work"),
            ("notes", 1, "work"), ("notes", -1, "dotfiles"),
        ):
            with self.subTest(current=current, step=step):
                self.assertEqual(manager.cycle_target(names, current, step), expected)

    def test_sort_is_deterministic_and_deduplicates(self):
        self.assertEqual(manager.session_names(["", "work", "Alpha", "alpha", "work"]), ["", "Alpha", "alpha", "work"])

    def test_no_sessions_and_single_session(self):
        self.assertIsNone(manager.cycle_target([], "", 1))
        self.assertEqual(manager.cycle_target([""], "", 1), "")
        self.assertEqual(manager.cycle_target(["work"], "work", -1), "work")

    def test_unassigned_or_missing_current_enters_first_or_last_session(self):
        for current in ("", "closed"):
            self.assertEqual(manager.cycle_target(["b", "a"], current, 1), "a")
            self.assertEqual(manager.cycle_target(["b", "a"], current, -1), "b")

    def test_invalid_cycle_step(self):
        for step in (0, 2, -2):
            with self.assertRaises(ValueError):
                manager.cycle_target([], "", step)

    def test_previous_session_skips_closed_and_current_sessions(self):
        self.assertEqual(manager.previous_target(["a", "c"], "c", ["a", "closed", "c"]), "a")
        self.assertEqual(manager.previous_target(["a", "c"], "", ["a", "c"]), "c")
        self.assertIsNone(manager.previous_target(["c"], "c", ["closed", "c"]))
        self.assertIsNone(manager.previous_target(["a"], "a", []))

    def test_session_name_validation(self):
        self.assertEqual(manager.validate_name("  project notes  "), "project notes")
        for name in ("", " ", ".", "!", "bad\nname", "bad\x1bname"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                manager.validate_name(name)


class SessionCreationTests(unittest.TestCase):
    def setUp(self):
        self.window = make_window()
        self.boss = make_boss(self.window)
        self.switch = patch.object(manager, "switch_to_session", return_value=False).start()
        self.launch = patch.object(manager, "launch", return_value=object()).start()
        self.history = patch.object(manager, "append_to_session_history").start()
        self.addCleanup(patch.stopall)

    def test_new_session_is_fresh_shell_in_source_directory(self):
        manager.start_session(self.boss, self.window.id, "project notes")
        self.switch.assert_called_once_with(self.boss, "project notes", only_if_actual_windows_present=True)
        self.launch.assert_called_once()
        boss, opts, command = self.launch.call_args.args
        self.assertIs(boss, self.boss)
        self.assertEqual(opts.type, "tab")
        self.assertEqual(opts.cwd, "current")
        self.assertEqual(opts.source_window, "id:101")
        self.assertEqual(opts.next_to, "id:101")
        self.assertEqual(opts.add_to_session, "project notes")
        self.assertEqual(command, [])  # No command: Kitty starts the configured shell.
        self.assertEqual(self.history.call_args_list, [call(""), call("project notes")])
        self.boss.refresh_active_tab_bar.assert_called_once()

    def test_existing_session_is_focused_without_creating_a_duplicate(self):
        self.switch.return_value = True
        manager.start_session(self.boss, 101, "work")
        self.launch.assert_not_called()
        self.assertEqual(self.history.call_args_list, [call(""), call("work")])

    def test_cancel_or_closed_source_does_nothing(self):
        manager.start_session(self.boss, 101, "")
        manager.start_session(self.boss, 999, "work")
        self.switch.assert_not_called()
        self.launch.assert_not_called()
        self.boss.show_error.assert_not_called()

    def test_invalid_name_shows_error_without_launching(self):
        manager.start_session(self.boss, 101, "!")
        self.boss.show_error.assert_called_once()
        self.launch.assert_not_called()

    def test_failed_launch_does_not_record_history(self):
        self.launch.return_value = None
        manager.start_session(self.boss, 101, "work")
        self.history.assert_not_called()
        self.boss.refresh_active_tab_bar.assert_not_called()

    def test_launch_error_is_shown(self):
        self.launch.side_effect = OSError("Cannot start shell")
        manager.start_session(self.boss, 101, "work")
        self.boss.show_error.assert_called_once_with("Cannot create session", "Cannot start shell")
        self.history.assert_not_called()


class SessionPickerTests(unittest.TestCase):
    def setUp(self):
        patch.object(manager, "saved_session_files", return_value={}).start()
        patch.object(native, "goto_session_history", []).start()
        self.addCleanup(patch.stopall)

    def test_picker_lists_named_sessions_and_unassigned_tabs(self):
        old = make_window(1, "", 1)
        recent = make_window(2, "", 2)
        work = make_window(3, "work", 3)
        boss = make_boss(old, recent, work, current="work")
        with patch.object(manager, "switch_to_session") as switch:
            manager.pick_session(boss)
            self.assertEqual(picker_entries(boss), ["Unassigned / startup tabs", "work (current)"])
            callback = picker_callback(boss)
            callback({"index": 1})
            switch.assert_called_once_with(boss, "work", only_if_actual_windows_present=True)
            callback(None)
            callback({"index": 0})
            boss.set_active_window.assert_called_once_with(recent, switch_os_window_if_needed=True)

    def test_picker_uses_tab_label_instead_of_treating_pane_as_unassigned(self):
        window = make_window()
        window.tabref().created_in_session_name = "work"
        boss = make_boss(window, current="work")
        manager.pick_session(boss)
        self.assertEqual(picker_entries(boss), ["work (current)"])
        boss.show_error.assert_not_called()

    def test_unassigned_choice_is_safe_if_window_closes_or_changes_session(self):
        window = make_window()
        boss = make_boss(window)
        manager.pick_session(boss)
        callback = picker_callback(boss)
        window.created_in_session_name = "work"
        callback({"index": 0})
        boss.window_id_map.clear()
        boss.all_windows = ()
        callback({"index": 0})
        boss.set_active_window.assert_not_called()


class SessionHandlerTests(unittest.TestCase):
    def setUp(self):
        patch.object(native, "goto_session_history", []).start()
        self.addCleanup(patch.stopall)

    def test_pick_opens_combined_picker_for_original_window(self):
        window = make_window()
        boss = make_boss(window)
        with patch.object(manager, "pick_session") as picker:
            manager.handle_result(["session_manager.py", "pick"], None, 101, boss)
            picker.assert_called_once_with(boss, 101)
        self.assertTrue(manager.handle_result.no_ui)

    def test_cycle_uses_native_switching_and_skips_singleton(self):
        window = make_window(session="a")
        boss = make_boss(window, make_window(102, "b"), current="a")
        with patch.object(manager, "switch_to_session") as switch:
            manager.handle_result(["session_manager.py", "next"], None, 101, boss)
            switch.assert_called_once_with(boss, "b", only_if_actual_windows_present=True)
            switch.reset_mock()
            boss.all_windows = (window,)
            manager.handle_result(["session_manager.py", "prev"], None, 101, boss)
            switch.assert_not_called()

    def test_last_session_uses_live_history_and_toggles(self):
        window = make_window(session="a")
        boss = make_boss(window, make_window(102, "c"), current="c")
        with patch.object(native, "goto_session_history", ["a", "closed", "c"]):
            with patch.object(manager, "switch_to_session") as switch:
                manager.handle_result(["session_manager.py", "last"], None, 101, boss)
                switch.assert_called_once_with(boss, "a", only_if_actual_windows_present=True)
            # Exercise native history mutation, not just a mocked switch.
            def focus(window, **kwargs):
                boss.active_session = window.created_in_session_name
            boss.set_active_window.side_effect = focus
            manager.handle_result(["session_manager.py", "last"], None, 101, boss)
            self.assertEqual(boss.active_session, "a")
            manager.handle_result(["session_manager.py", "last"], None, 101, boss)
            self.assertEqual(boss.active_session, "c")

    def test_missing_target_and_invalid_arguments(self):
        boss = make_boss()
        manager.handle_result(["session_manager.py", "pick"], None, 999, boss)
        boss.run_kitten_with_metadata.assert_not_called()
        for args in ([], ["session_manager.py"], ["session_manager.py", "invalid"], ["session_manager.py", "new"]):
            with self.assertRaises(ValueError):
                manager.handle_result(args, None, 999, boss)

    def test_real_native_switch_focuses_most_recent_window_and_records_history(self):
        older = make_window(1, "work", 1)
        recent = make_window(2, "work", 2)
        boss = make_boss(older, recent)
        with patch.object(native, "goto_session_history", []):
            self.assertTrue(manager.switch_to_session(boss, "work", only_if_actual_windows_present=True))
            boss.set_active_window.assert_called_once_with(recent, switch_os_window_if_needed=True)
            self.assertEqual(native.goto_session_history, ["work"])
            self.assertFalse(manager.switch_to_session(boss, "closed", only_if_actual_windows_present=True))

    def test_configuration_parses_and_enables_session_filter(self):
        bad_lines = []
        opts = load_config(str(KITTY_DIR / "kitty.conf"), accumulate_bad_lines=bad_lines)
        self.assertEqual(bad_lines, [])
        self.assertEqual(opts.tab_bar_filter, "session:.")
        definitions = {
            kd.definition for mode in opts.keyboard_modes.values()
            for defs in mode.keymap.values() for kd in defs
        }
        self.assertNotIn("kitten ~/dotfiles/kitty/session_manager.py new", definitions)
        for action in ("pick", "last", "prev", "next"):
            self.assertIn(f"kitten ~/dotfiles/kitty/session_manager.py {action}", definitions)
        self.assertIn("launch --type=tab --cwd=current --add-to-session=.", definitions)

    def test_quick_terminal_shares_appearance_but_uses_default_shortcuts(self):
        bad_lines = []
        main = load_config(str(KITTY_DIR / "kitty.conf"), accumulate_bad_lines=bad_lines)
        quick = load_config(str(KITTY_DIR / "quick-terminal.conf"), accumulate_bad_lines=bad_lines)
        defaults = load_config("/dev/null", accumulate_bad_lines=bad_lines)
        self.assertEqual(bad_lines, [])
        for name in ("font_family", "font_size", "background", "foreground", "cursor",
                     "window_border_width"):
            with self.subTest(option=name):
                self.assertEqual(getattr(quick, name), getattr(main, name))
        def bindings(options):
            return sorted((str(key), tuple(k.definition for k in defs))
                          for mode in options.keyboard_modes.values() for key, defs in mode.keymap.items())
        self.assertEqual(bindings(quick), bindings(defaults))
        self.assertIsNone(quick.startup_session)
        self.assertEqual(quick.tab_bar_style, "hidden")
        self.assertEqual(main.tab_bar_style, "custom")
        self.assertTrue(quick.draw_window_borders_for_single_window)
        self.assertFalse(main.draw_window_borders_for_single_window)
        self.assertEqual(quick.active_border_color, main.active_border_color)
        self.assertIn("kitty_conf quick-terminal.conf", (KITTY_DIR / "quick-access-terminal.conf").read_text())


class StartupSessionNavigationTests(unittest.TestCase):
    def setUp(self):
        patch.object(manager, "saved_session_files", return_value={}).start()
        self.startup = make_window(1, "", 1)
        self.work = make_window(2, "work", 2)
        self.boss = make_boss(self.startup, self.work, current="work")
        # Reproduce an existing instance after reloading the fixed helper:
        # native history never recorded the original unnamed group.
        patch.object(native, "goto_session_history", ["work"]).start()
        self.addCleanup(patch.stopall)
        self.tick = 2

        def focus(window, **kwargs):
            self.tick += 1
            window.last_focused_at = self.tick
            self.boss.active_session = manager.window_session(window)

        self.boss.set_active_window.side_effect = focus

    def dispatch(self, action):
        window = next(w for w in self.boss.all_windows if manager.window_session(w) == self.boss.active_session)
        manager.handle_result(["session_manager.py", action], None, window.id, self.boss)

    def test_both_cycle_directions_include_startup_without_renaming_it(self):
        self.assertEqual(manager.loaded_session_names(self.boss), ["", "work"])
        for action in ("next", "prev"):
            self.dispatch(action)
            self.assertEqual(self.boss.active_session, "")
            self.dispatch(action)
            self.assertEqual(self.boss.active_session, "work")
        self.assertEqual(self.startup.created_in_session_name, "")
        self.assertEqual(self.startup.tabref().created_in_session_name, "")

    def test_previous_toggles_with_startup_after_reloading_existing_instance(self):
        self.dispatch("last")
        self.assertEqual(self.boss.active_session, "")
        self.dispatch("last")
        self.assertEqual(self.boss.active_session, "work")
        self.dispatch("last")
        self.assertEqual(self.boss.active_session, "")

    def test_picker_selection_records_startup_in_shared_history(self):
        manager.pick_session(self.boss)
        callback = picker_callback(self.boss)
        callback({"index": 0})
        self.assertEqual(self.boss.active_session, "")
        self.dispatch("last")
        self.assertEqual(self.boss.active_session, "work")
        self.dispatch("last")
        self.assertEqual(self.boss.active_session, "")

    def test_closed_startup_group_is_not_recreated(self):
        self.boss.all_windows = (self.work,)
        self.boss.window_id_map.pop(self.startup.id)
        native.goto_session_history.insert(0, "")
        for action in ("last", "next", "prev"):
            self.dispatch(action)
            self.assertEqual(self.boss.active_session, "work")
        self.boss.set_active_window.assert_not_called()

    def test_tab_label_fallback_can_be_selected_without_renaming_pane(self):
        self.startup.tabref().created_in_session_name = "notes"
        self.assertTrue(manager.switch_group(self.boss, "notes"))
        self.assertEqual(self.boss.active_session, "notes")
        self.assertEqual(self.startup.created_in_session_name, "")


class SavedSessionTests(unittest.TestCase):
    def setUp(self):
        patch.object(native, "goto_session_history", ["home"]).start()
        patch.object(native, "seen_session_paths", {}).start()
        self.addCleanup(patch.stopall)
        self.home = make_window(1, "home", 1)
        self.boss = make_boss(self.home, current="home")
        self.boss.goto_session = Mock()

    def test_directory_discovery_only_reads_session_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "dots.kitty-session").write_text("launch\n")
            (root / "notes.txt").write_text("not a session\n")
            (root / "folder.kitty-session").mkdir()
            self.assertEqual(manager.saved_session_files(root), {"dots": root / "dots.kitty-session"})
            self.assertEqual(manager.saved_session_files(root / "missing"), {})
            with patch.object(manager, "config_dir", str(root)):
                (root / "sessions").mkdir()
                (root / "sessions/home.kitty-session").write_text("launch\n")
                self.assertEqual(set(manager.saved_session_files()), {"home"})

    def test_picker_merges_presets_and_live_sessions_without_duplicates(self):
        saved = {name: Path(f"/presets/{name}.kitty-session") for name in ("home", "dots")}
        with patch.object(manager, "saved_session_files", return_value=saved):
            manager.pick_session(self.boss)
            self.assertEqual(picker_entries(self.boss), ["dots (open)", "home (current)"])
            callback = picker_callback(self.boss)
            callback(None)
            callback({"index": 1})
            self.boss.goto_session.assert_not_called()

    def test_selecting_preset_opens_once_then_switches_existing_session(self):
        path = Path("/presets/dots.kitty-session")
        def opened(filename):
            dots = make_window(2, "dots", 2)
            self.boss.all_windows += (dots,)
            self.boss.window_id_map[dots.id] = dots
            self.boss.active_session = "dots"
        self.boss.goto_session.side_effect = opened
        with patch.object(manager, "saved_session_files", return_value={"dots": path}):
            manager.pick_session(self.boss)
            callback = picker_callback(self.boss)
            callback({"index": 0})
            self.boss.goto_session.assert_called_once_with(str(path))
            self.assertEqual(native.goto_session_history, ["home", "dots"])
            callback({"index": 0})
            self.boss.goto_session.assert_called_once()

    def test_unopened_presets_are_not_started_by_cycling(self):
        with patch.object(manager, "saved_session_files", return_value={"dots": Path("/presets/dots.kitty-session")}):
            for action in ("next", "prev", "last"):
                manager.handle_result(["session_manager.py", action], None, 1, self.boss)
        self.boss.goto_session.assert_not_called()
        self.boss.set_active_window.assert_not_called()

    def test_failed_preset_load_does_not_add_phantom_history(self):
        with patch.object(manager, "saved_session_files", return_value={"dots": Path("/missing/dots.kitty-session")}):
            manager.pick_session(self.boss)
            picker_callback(self.boss)({"index": 0})
        self.assertEqual(native.goto_session_history, ["home"])

    def test_repository_presets_parse_as_single_shell_in_correct_directory(self):
        opts = load_config(str(KITTY_DIR / "kitty.conf"))
        self.assertEqual(Path(opts.startup_session).name, "home.kitty-session")
        directories = {
            "home": Path.home(),
            "dots": Path.home() / "dotfiles",
            "ai-learn": Path.home() / "dev/kumarmo2/ai-learning",
            "stillwave": Path.home() / "dev/kumarmo2/wallpaper-engine-zig",
        }
        for name, directory in directories.items():
            with self.subTest(session=name):
                path = KITTY_DIR / "sessions" / f"{name}.kitty-session"
                sessions = list(native.parse_session(path.read_text(), opts, session_arg=str(path), session_path=str(path)))
                self.assertEqual(len(sessions), 1)
                session = sessions[0]
                self.assertEqual(session.session_name, name)
                self.assertEqual(len(session.tabs), 1)
                tab = session.tabs[0]
                self.assertEqual(tab.layout, "splits")
                self.assertEqual(Path(tab.cwd), directory)
                self.assertEqual(len(tab.windows), 1)
                self.assertEqual(tab.windows[0].launch_spec.args, [])
                self.assertEqual(Path(tab.windows[0].launch_spec.opts.cwd), directory)


class FzfOverlayLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.window = make_window()
        self.boss = make_boss(self.window)
        patch.object(manager, "saved_session_files", return_value={}).start()
        patch.object(native, "goto_session_history", []).start()
        self.addCleanup(patch.stopall)

    def test_creation_waits_until_overlay_is_removed(self):
        manager.pick_session(self.boss)
        callbacks = self.boss.run_kitten_with_metadata.call_args.kwargs
        self.assertIs(callbacks["window"], self.window)
        with patch.object(manager, "start_session") as start:
            callbacks["custom_callback"]({"query": "project notes"}, 101, self.boss)
            start.assert_not_called()
            callbacks["action_on_removal"](101, self.boss)
            start.assert_called_once_with(self.boss, 101, "project notes")

    def test_cancellation_and_closed_source_do_nothing(self):
        manager.pick_session(self.boss)
        done = picker_callback(self.boss)
        with patch.object(manager, "start_session") as start:
            done(None)
            self.boss.window_id_map.clear()
            done({"query": "work"})
            start.assert_not_called()
        self.boss.set_active_window.assert_not_called()

    def test_empty_list_still_opens_picker_for_creation(self):
        self.boss.all_windows = ()
        manager.pick_session(self.boss)
        self.assertEqual(picker_entries(self.boss), [])
        with patch.object(manager, "start_session") as start:
            picker_callback(self.boss)({"query": "work"})
            start.assert_called_once_with(self.boss, 101, "work")

    def test_missing_binary_and_invalid_selection_show_errors_after_removal(self):
        manager.pick_session(self.boss)
        done = picker_callback(self.boss)
        for answer in ({"error": "fzf not found"}, {"index": 99}, {"index": True}, {"index": -1}, "bad"):
            with self.subTest(answer=answer):
                self.boss.show_error.reset_mock()
                done(answer)
                self.boss.show_error.assert_called_once()
        self.boss.set_active_window.assert_not_called()


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)
