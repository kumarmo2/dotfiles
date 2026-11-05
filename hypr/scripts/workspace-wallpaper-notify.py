#!/usr/bin/env python3
"""Run stillwave only while the focused Hyprland workspace is empty."""

import fcntl
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import sys
import time


EVENTS = {
    "workspace", "workspacev2", "focusedmon", "focusedmonv2",
    "openwindow", "closewindow", "movewindow", "movewindowv2",
    "activespecial", "activespecialv2", "pin", "changefloatingmode",
    "activewindow", "activewindowv2", "monitoradded", "monitorremoved",
}


def hypr_json(command):
    result = subprocess.run(
        ["hyprctl", "-j", command], check=True, capture_output=True, text=True,
        timeout=3,
    )
    return json.loads(result.stdout)


def workspace_state(monitors, clients):
    monitor = next(m for m in monitors if m.get("focused"))
    workspace = monitor["activeWorkspace"]
    special = monitor.get("specialWorkspace", {})
    workspace_ids = {workspace["id"]}
    if special.get("id"):
        workspace_ids.add(special["id"])
    occupied = any(
        client.get("mapped", True)
        and not client.get("hidden", False)
        and (
            client["workspace"]["id"] in workspace_ids
            or (client.get("pinned", False) and client.get("monitor") == monitor["id"])
        )
        for client in clients
    )
    return (monitor["name"], workspace["id"], workspace["name"], not occupied)


class WallpaperProcess:
    """Own one foreground child; never discover or kill unrelated instances."""

    def __init__(self, log, log_path):
        self.log = log
        self.log_path = log_path
        self.process = None
        self.started_at = 0
        self.retry_at = 0
        self.retry_delay = 5

    def failed(self, message):
        print(
            f"{message}; retrying in {self.retry_delay}s. Log: {self.log_path}",
            file=sys.stderr, flush=True,
        )
        self.retry_at = time.monotonic() + self.retry_delay
        self.retry_delay = min(self.retry_delay * 2, 60)

    def reconcile(self, should_run):
        now = time.monotonic()
        if self.process is not None:
            code = self.process.poll()
            if code is not None:
                self.stop()
                if should_run:
                    self.failed(f"stillwave exited unexpectedly (status {code})")
            elif now - self.started_at >= 30:
                self.retry_delay = 5

        if not should_run:
            self.stop()
            return
        if self.process is not None or now < self.retry_at:
            return
        try:
            self.process = subprocess.Popen(
                ["stillwave", "run"], stdout=self.log, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            self.started_at = time.monotonic()
            print(f"Started stillwave (PID {self.process.pid})", flush=True)
        except OSError as exc:
            self.failed(f"Could not start stillwave: {exc}")

    def stop(self):
        if self.process is None:
            return
        process = self.process
        # Signal its private process group, including any helper processes.
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print("stillwave did not stop in 5s; sending SIGKILL", file=sys.stderr)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        self.process = None
        print("Stopped stillwave", flush=True)


def notify(state):
    monitor, _, workspace, show = state
    message = "Will show live wallpaper" if show else "Will not show live wallpaper"
    body = f"Workspace {workspace} on {monitor}: " + (
        "no application windows." if show else "application window present."
    )
    print(f"{message} — {body}", flush=True)
    try:
        result = subprocess.run(
            ["notify-send", "--app-name=Wallpaper MVP", "--expire-time=2500", message, body],
            timeout=5,
        )
        if result.returncode:
            print("Warning: notify-send failed", file=sys.stderr)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"Warning: could not send notification: {exc}", file=sys.stderr)


def main():
    for command in ("hyprctl", "notify-send", "stillwave"):
        if not shutil.which(command):
            raise RuntimeError(f"Required command not found: {command}")
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not signature or not runtime:
        raise RuntimeError("Run this script inside your Hyprland session")
    path = Path(runtime) / "hypr" / signature / ".socket2.sock"
    state_dir = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "workspace-wallpaper"
    state_dir.mkdir(parents=True, exist_ok=True)
    log_path = state_dir / "stillwave.log"
    previous = None
    desired = False
    state_valid = False

    # Prevent two copies of this controller from launching competing children.
    with (path.parent / "workspace-wallpaper.lock").open("a") as lock, \
            log_path.open("a", buffering=1) as log, \
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as events:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("A wallpaper controller is already running") from None
        events.connect(str(path))
        wallpaper = WallpaperProcess(log, log_path)
        print(f"stillwave output: {log_path}", flush=True)

        def refresh():
            nonlocal previous, desired, state_valid
            try:
                state = workspace_state(hypr_json("monitors"), hypr_json("clients"))
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration) as exc:
                print(f"Could not check workspace: {exc}", file=sys.stderr)
                # Fail closed rather than leave wallpaper running over applications.
                desired = False
                state_valid = False
            else:
                desired = state[-1]
                state_valid = True
                wallpaper.reconcile(desired)
                if state != previous:
                    notify(state)
                    previous = state
                return
            wallpaper.reconcile(desired)

        try:
            refresh()
            pending = b""
            while True:
                # A heartbeat notices crashes/retries even with no Hyprland events.
                if not select.select([events], [], [], 1)[0]:
                    if not state_valid:
                        refresh()
                    else:
                        wallpaper.reconcile(desired)
                    continue
                chunk = events.recv(65536)
                if not chunk:
                    raise RuntimeError("Hyprland event socket disconnected")
                pending += chunk
                lines = pending.split(b"\n")
                pending = lines.pop()
                relevant = any(
                    line.partition(b">>")[0].decode(errors="replace") in EVENTS
                    for line in lines
                )
                if relevant:
                    # Debounce briefly, but bound draining so checks cannot starve.
                    deadline = time.monotonic() + 0.3
                    while time.monotonic() < deadline and select.select([events], [], [], 0.1)[0]:
                        chunk = events.recv(65536)
                        if not chunk:
                            raise RuntimeError("Hyprland event socket disconnected")
                        pending += chunk
                        pending = pending.split(b"\n")[-1]
                    refresh()
                else:
                    wallpaper.reconcile(desired)
        finally:
            # Ignore repeated termination signals while reaping our child.
            for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(signum, signal.SIG_IGN)
            wallpaper.stop()


def interrupted(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, interrupted)
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
