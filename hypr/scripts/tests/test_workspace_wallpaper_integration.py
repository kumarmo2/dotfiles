"""End-to-end tests with fake Hyprland/CLI and an independently owned renderer.

No real wallpaper, notifications, or workspace changes are made.
"""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "stillwave-controller.py"


class ControllerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.runtime = self.root / "runtime"
        self.socket_dir = self.runtime / "hypr" / "test"
        self.socket_dir.mkdir(parents=True)
        self.records = self.root / "commands.jsonl"
        self.ready = self.root / "ready"
        self.ready.touch()
        self.state_file = self.root / "state.json"
        self.set_state(1, True)
        self.executable("hyprctl", '''
import json, os, sys
from pathlib import Path
state = json.loads(Path(os.environ["TEST_STATE"]).read_text())
if state.get("error"):
    print("invalid JSON")
else:
    print(json.dumps(state[sys.argv[-1]]))
''')
        self.executable("stillwave", '''
import json, os, sys
from pathlib import Path
command = sys.argv[1]
ready = Path(os.environ["TEST_READY"]).exists()
success = ready and command in ("hide", "show")
with open(os.environ["TEST_RECORDS"], "a") as file:
    file.write(json.dumps({"command": command, "success": success}) + "\\n")
if not success:
    print("NoRunningInstance" if not ready else "Forbidden lifecycle command", file=sys.stderr)
    sys.exit(1)
''')
        self.env = dict(
            os.environ,
            PATH=str(self.bin),
            HYPRLAND_INSTANCE_SIGNATURE="test",
            XDG_RUNTIME_DIR=str(self.runtime),
            TEST_STATE=str(self.state_file),
            TEST_RECORDS=str(self.records),
            TEST_READY=str(self.ready),
            PYTHONDONTWRITEBYTECODE="1",
        )
        # Represents the renderer started separately by Hyprland, not our controller.
        self.renderer = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(self.stop_renderer)
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(self.server.close)
        self.server.bind(str(self.socket_dir / ".socket2.sock"))
        self.server.listen()
        self.server.settimeout(5)
        self.output = (self.root / "controller.log").open("w+")
        self.addCleanup(self.output.close)
        self.controller = subprocess.Popen(
            [sys.executable, str(SCRIPT)], env=self.env,
            stdout=self.output, stderr=subprocess.STDOUT,
        )
        self.connection = None
        self.addCleanup(self.shutdown)
        self.connection, _ = self.server.accept()
        self.wait_for(lambda: self.count("show") == 1)

    def executable(self, name, body):
        path = self.bin / name
        path.write_text(f"#!{sys.executable}\n" + body)
        path.chmod(0o755)

    def set_state(self, workspace, empty, error=False):
        state = {
            "monitors": [{
                "id": 0, "name": "TEST-1", "focused": True,
                "activeWorkspace": {"id": workspace, "name": str(workspace)},
                "specialWorkspace": {},
            }],
            "clients": [] if empty else [{"workspace": {"id": workspace}, "mapped": True}],
            "error": error,
        }
        pending = self.state_file.with_suffix(".tmp")
        pending.write_text(json.dumps(state))
        pending.replace(self.state_file)

    def events(self):
        if not self.records.exists():
            return []
        return [json.loads(line) for line in self.records.read_text().splitlines() if line]

    def count(self, command, success=True):
        return sum(item == {"command": command, "success": success} for item in self.events())

    def wait_for(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail("Timed out; controller output:\n" + (self.root / "controller.log").read_text())

    def switch(self, workspace, empty, error=False):
        self.set_state(workspace, empty, error)
        self.connection.sendall(f"workspacev2>>{workspace},{workspace}\n".encode())

    def stop_renderer(self):
        if self.renderer.poll() is None:
            self.renderer.terminate()
            self.renderer.wait(timeout=3)

    def shutdown(self):
        if self.controller.poll() is None:
            self.controller.terminate()
            try:
                self.controller.wait(timeout=7)
            except subprocess.TimeoutExpired:
                self.controller.kill()
                self.controller.wait(timeout=3)
        if self.connection is not None:
            self.connection.close()

    def test_workspace_transitions_only_change_visibility(self):
        self.switch(2, True)
        time.sleep(0.4)
        self.assertEqual(self.count("show"), 1)
        self.assertEqual(self.count("hide"), 0)
        self.switch(1, False)
        self.wait_for(lambda: self.count("hide") == 1)
        self.switch(2, False)
        time.sleep(0.4)
        self.assertEqual(self.count("show"), 1)
        self.assertEqual(self.count("hide"), 1)
        self.switch(3, True)
        self.wait_for(lambda: self.count("show") == 2)
        self.assertTrue(all(item["command"] in ("show", "hide") for item in self.events()))
        self.assertIsNone(self.renderer.poll())

    def test_sigterm_leaves_renderer_running(self):
        before = self.events()
        self.controller.terminate()
        self.assertEqual(self.controller.wait(timeout=7), 0)
        self.assertEqual(self.events(), before)
        self.assertIsNone(self.renderer.poll())

    def test_socket_disconnect_leaves_renderer_running(self):
        self.connection.close()
        self.assertEqual(self.controller.wait(timeout=7), 1)
        self.assertIsNone(self.renderer.poll())
        self.assertTrue(all(item["command"] in ("show", "hide") for item in self.events()))

    def test_second_controller_is_rejected(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], env=self.env,
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("already running", result.stderr)
        self.assertEqual(self.count("show"), 1)

    def test_query_error_hides_and_recovers(self):
        self.switch(1, True, error=True)
        self.wait_for(lambda: self.count("hide") == 1)
        self.set_state(1, True)
        self.wait_for(lambda: self.count("show") == 2)
        self.assertIsNone(self.renderer.poll())

    def test_unavailable_renderer_retries_without_workspace_events(self):
        self.ready.unlink()
        self.switch(1, False)
        self.wait_for(lambda: self.count("hide", success=False) >= 1)
        self.ready.touch()
        self.wait_for(lambda: self.count("hide") == 1)
        self.assertIsNone(self.renderer.poll())

    def test_restart_resyncs_hidden_state_without_workspace_events(self):
        self.switch(1, False)
        self.wait_for(lambda: self.count("hide") == 1)
        self.stop_renderer()
        self.renderer = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.wait_for(lambda: self.count("hide") == 2, timeout=7)
        self.assertIsNone(self.renderer.poll())


if __name__ == "__main__":
    unittest.main()
