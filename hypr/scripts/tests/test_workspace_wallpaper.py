"""Run with: python3 -m unittest discover -s hypr/scripts/tests -v"""

import importlib.util
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "workspace-wallpaper-notify.py"
spec = importlib.util.spec_from_file_location("wallpaper", SCRIPT)
wallpaper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wallpaper)


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.controller = wallpaper.WallpaperProcess(Mock(), Path("test.log"))
        self.child = Mock(pid=12345)
        self.child.poll.return_value = None
        self.popen = patch.object(wallpaper.subprocess, "Popen", return_value=self.child)
        self.spawn = self.popen.start()
        self.addCleanup(self.popen.stop)
        self.signals = patch.object(wallpaper.os, "killpg")
        self.kill = self.signals.start()
        self.addCleanup(self.signals.stop)

    def test_occupied_to_occupied_does_nothing(self):
        self.controller.reconcile(False)
        self.controller.reconcile(False)
        self.spawn.assert_not_called()
        self.kill.assert_not_called()

    def test_empty_to_empty_starts_once(self):
        self.controller.reconcile(True)
        self.controller.reconcile(True)
        self.spawn.assert_called_once()
        self.assertEqual(self.spawn.call_args.args[0], ["stillwave", "run"])
        self.assertTrue(self.spawn.call_args.kwargs["start_new_session"])

    def test_stop_only_once(self):
        self.controller.reconcile(True)
        self.controller.reconcile(False)
        self.controller.reconcile(False)
        self.kill.assert_called_once_with(12345, signal.SIGTERM)
        self.child.wait.assert_called_once_with(timeout=5)

    def test_force_kill_on_timeout(self):
        self.controller.reconcile(True)
        self.child.wait.side_effect = [subprocess.TimeoutExpired("stillwave", 5), 0]
        self.controller.stop()
        self.assertEqual(self.kill.call_args_list[-1].args, (12345, signal.SIGKILL))
        self.assertIsNone(self.controller.process)

    def test_launch_error_backs_off(self):
        self.spawn.side_effect = OSError("cannot execute")
        with patch.object(wallpaper.time, "monotonic", return_value=100):
            self.controller.reconcile(True)
            self.controller.reconcile(True)
        self.spawn.assert_called_once()
        self.assertEqual(self.controller.retry_at, 105)
        self.assertIsNone(self.controller.process)

    def test_crash_backs_off_and_retries(self):
        with patch.object(wallpaper.time, "monotonic", return_value=100):
            self.controller.reconcile(True)
            self.child.poll.return_value = 1
            self.controller.reconcile(True)
            self.controller.reconcile(True)
        self.assertEqual(self.spawn.call_count, 1)
        self.assertEqual(self.controller.retry_at, 105)
        with patch.object(wallpaper.time, "monotonic", return_value=106):
            self.child.poll.return_value = None
            self.controller.reconcile(True)
        self.assertEqual(self.spawn.call_count, 2)

    def test_retry_delay_caps_at_one_minute(self):
        self.spawn.side_effect = OSError("cannot execute")
        delays = []
        for now in (0, 100, 200, 300, 400, 500):
            with patch.object(wallpaper.time, "monotonic", return_value=now):
                self.controller.reconcile(True)
                delays.append(self.controller.retry_at - now)
        self.assertEqual(delays, [5, 10, 20, 40, 60, 60])

    def test_stable_run_resets_backoff(self):
        with patch.object(wallpaper.time, "monotonic", return_value=100):
            self.controller.reconcile(True)
        self.controller.retry_delay = 60
        with patch.object(wallpaper.time, "monotonic", return_value=131):
            self.controller.reconcile(True)
        self.assertEqual(self.controller.retry_delay, 5)

    def test_crash_while_occupied_does_not_restart(self):
        self.controller.reconcile(True)
        self.child.poll.return_value = 1
        self.controller.reconcile(False)
        self.controller.reconcile(False)
        self.spawn.assert_called_once()
        self.assertIsNone(self.controller.process)

    def test_already_exited_child_can_be_stopped(self):
        self.controller.reconcile(True)
        self.kill.side_effect = ProcessLookupError
        self.controller.stop()
        self.assertIsNone(self.controller.process)
        self.child.wait.assert_called_once_with(timeout=5)

    def test_notification_timeout_is_nonfatal(self):
        with patch.object(wallpaper.subprocess, "run", side_effect=subprocess.TimeoutExpired("notify-send", 5)):
            wallpaper.notify(("DP-1", 1, "1", True))

    def test_notification_failure_is_nonfatal(self):
        with patch.object(wallpaper.subprocess, "run", side_effect=OSError("no notifier")):
            wallpaper.notify(("DP-1", 1, "1", True))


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
        ]:
            with self.subTest(client=client):
                state = wallpaper.workspace_state([monitor], [] if client is None else [client])
                self.assertEqual(state[-1], show)


class ChildIntegrationTests(unittest.TestCase):
    def test_real_child_lifecycle_without_launching_wallpaper(self):
        real_popen = subprocess.Popen
        with tempfile.TemporaryFile() as log:
            controller = wallpaper.WallpaperProcess(log, Path("test.log"))
            # Exercise real process groups using sleep, not the user's wallpaper.
            with patch.object(wallpaper.subprocess, "Popen", side_effect=lambda *a, **kw: real_popen(["sleep", "30"], **kw)):
                try:
                    controller.reconcile(True)
                    child = controller.process
                    self.assertIsNone(child.poll())
                    controller.reconcile(False)
                    self.assertEqual(child.returncode, -signal.SIGTERM)
                    self.assertIsNone(controller.process)
                finally:
                    controller.stop()


if __name__ == "__main__":
    unittest.main()
