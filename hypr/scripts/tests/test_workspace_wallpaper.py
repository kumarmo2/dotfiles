"""Run with: python3 -m unittest discover -s hypr/scripts/tests -v"""

import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "stillwave-controller.py"
spec = importlib.util.spec_from_file_location("wallpaper", SCRIPT)
wallpaper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wallpaper)


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.controller = wallpaper.WallpaperVisibility()
        self.runner = patch.object(wallpaper.subprocess, "run")
        self.run = self.runner.start()
        self.addCleanup(self.runner.stop)
        self.clock = patch.object(wallpaper.time, "monotonic", return_value=100)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    def commands(self):
        return [call.args[0] for call in self.run.call_args_list]

    def test_initial_occupied_workspace_hides(self):
        self.controller.reconcile(False)
        self.assertEqual(self.commands(), [["stillwave", "hide"]])
        self.assertFalse(self.controller.visible)
        self.assertTrue(self.run.call_args.kwargs["check"])
        self.assertEqual(self.run.call_args.kwargs["timeout"], 6)

    def test_initial_empty_workspace_shows(self):
        self.controller.reconcile(True)
        self.assertEqual(self.commands(), [["stillwave", "show"]])
        self.assertTrue(self.controller.visible)

    def test_empty_to_empty_does_not_repeat_command(self):
        self.controller.reconcile(True)
        self.controller.reconcile(True)
        self.run.assert_called_once()

    def test_occupied_to_occupied_does_not_repeat_command(self):
        self.controller.reconcile(False)
        self.controller.reconcile(False)
        self.run.assert_called_once()

    def test_transitions_only_show_and_hide(self):
        for show in (True, False, False, True):
            self.controller.reconcile(show)
        self.assertEqual(self.commands(), [
            ["stillwave", "show"], ["stillwave", "hide"], ["stillwave", "show"],
        ])

    def test_failed_command_does_not_mark_state_applied(self):
        self.run.side_effect = subprocess.CalledProcessError(1, "stillwave", stderr="NoRunningInstance")
        self.controller.reconcile(True)
        self.controller.reconcile(True)
        self.run.assert_called_once()
        self.assertIsNone(self.controller.visible)
        self.assertEqual(self.controller.retry_at, 101)

    def test_startup_race_retries_without_new_decision(self):
        self.run.side_effect = [subprocess.CalledProcessError(1, "stillwave"), None]
        self.controller.reconcile(False)
        self.now.return_value = 101
        self.controller.reconcile(False)
        self.assertEqual(self.commands(), [["stillwave", "hide"], ["stillwave", "hide"]])
        self.assertFalse(self.controller.visible)
        self.assertEqual(self.controller.retry_delay, 1)

    def test_new_decision_bypasses_previous_backoff(self):
        self.run.side_effect = [OSError("not ready"), None]
        self.controller.reconcile(True)
        self.controller.reconcile(False)
        self.assertEqual(self.commands(), [["stillwave", "show"], ["stillwave", "hide"]])
        self.assertFalse(self.controller.visible)

    def test_timeout_is_retried(self):
        self.run.side_effect = subprocess.TimeoutExpired("stillwave", 6)
        self.controller.reconcile(False)
        self.assertIsNone(self.controller.visible)
        self.assertEqual(self.controller.retry_at, 101)

    def test_retry_delay_caps_at_thirty_seconds(self):
        self.run.side_effect = OSError("not ready")
        delays = []
        for now in range(0, 700, 100):
            self.now.return_value = now
            self.controller.reconcile(True)
            delays.append(self.controller.retry_at - now)
        self.assertEqual(delays, [1, 2, 4, 8, 16, 30, 30])

    def test_resync_reapplies_after_renderer_restart(self):
        self.controller.reconcile(False)
        self.now.return_value = 104
        self.controller.reconcile(False)
        self.run.assert_called_once()
        self.now.return_value = 105
        self.controller.reconcile(False)
        self.assertEqual(self.commands(), [["stillwave", "hide"], ["stillwave", "hide"]])


class WorkspaceTests(unittest.TestCase):
    def test_workspace_occupancy(self):
        monitor = {
            "id": 0, "name": "DP-1", "focused": True,
            "activeWorkspace": {"id": 1, "name": "1"},
            "specialWorkspace": {"id": -99},
        }
        for client, show in [
            (None, True),
            ({"workspace": {"id": 1}}, False),
            ({"workspace": {"id": 2}}, True),
            ({"workspace": {"id": -99}}, False),
            ({"workspace": {"id": 1}, "hidden": True}, True),
            ({"workspace": {"id": 1}, "mapped": False}, True),
            ({"workspace": {"id": 2}, "pinned": True, "monitor": 0}, False),
            ({"workspace": {"id": 2}, "pinned": True, "monitor": 1}, True),
        ]:
            with self.subTest(client=client):
                state = wallpaper.workspace_state([monitor], [] if client is None else [client])
                self.assertEqual(state[-1], show)


if __name__ == "__main__":
    unittest.main()
