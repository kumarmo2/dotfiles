"""End-to-end controller tests with isolated fake Hyprland and executables.

No real wallpaper, desktop notifications, or workspace changes are made.
"""

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "workspace-wallpaper-notify.py"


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
        self.records = self.root / "children.jsonl"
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
        self.executable("notify-send", "pass\n")
        self.executable("stillwave", '''
import json, os, signal

def record(event):
    with open(os.environ["TEST_RECORDS"], "a") as file:
        file.write(json.dumps({"event": event, "pid": os.getpid()}) + "\\n")

def stop(signum, frame):
    record("stop")
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)
record("start")
while True:
    signal.pause()
''')
        self.env = dict(
            os.environ,
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
            HYPRLAND_INSTANCE_SIGNATURE="test",
            XDG_RUNTIME_DIR=str(self.runtime),
            XDG_STATE_HOME=str(self.root / "state"),
            TEST_STATE=str(self.state_file),
            TEST_RECORDS=str(self.records),
            PYTHONDONTWRITEBYTECODE="1",
        )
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
        self.wait_for(lambda: self.count("start") == 1)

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

    def count(self, event):
        return sum(item["event"] == event for item in self.events())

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
        # Defensive cleanup if a failing controller left its fake wallpaper alive.
        for pid in {item["pid"] for item in self.events()}:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def test_workspace_transitions_do_not_duplicate_start_or_stop(self):
        self.switch(2, True)
        time.sleep(0.4)
        self.assertEqual(self.count("start"), 1)
        self.assertEqual(self.count("stop"), 0)
        self.switch(1, False)
        self.wait_for(lambda: self.count("stop") == 1)
        self.switch(2, False)
        time.sleep(0.4)
        self.assertEqual(self.count("start"), 1)
        self.assertEqual(self.count("stop"), 1)
        self.switch(3, True)
        self.wait_for(lambda: self.count("start") == 2)

    def test_sigterm_reaps_wallpaper(self):
        self.controller.terminate()
        self.assertEqual(self.controller.wait(timeout=7), 0)
        self.assertEqual(self.count("stop"), 1)

    def test_socket_disconnect_stops_wallpaper(self):
        self.connection.close()
        self.assertEqual(self.controller.wait(timeout=7), 1)
        self.assertEqual(self.count("stop"), 1)

    def test_second_controller_is_rejected(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], env=self.env,
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("already running", result.stderr)
        self.assertEqual(self.count("start"), 1)

    def test_query_error_stops_wallpaper_and_recovers(self):
        self.switch(1, True, error=True)
        self.wait_for(lambda: self.count("stop") == 1)
        self.set_state(1, True)
        # Recovery must work on the heartbeat without a new socket event.
        self.wait_for(lambda: self.count("start") == 2)

    def test_crash_is_retried_without_workspace_events(self):
        pid = self.events()[0]["pid"]
        os.kill(pid, signal.SIGKILL)
        self.wait_for(lambda: self.count("start") == 2, timeout=9)
        self.assertNotEqual(self.events()[-1]["pid"], pid)


if __name__ == "__main__":
    unittest.main()
