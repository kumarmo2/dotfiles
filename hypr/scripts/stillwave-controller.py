#!/usr/bin/env python3
"""Show/hide an existing stillwave instance based on workspace occupancy."""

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


class WallpaperVisibility:
    """Control visibility only; the stillwave process belongs to autostart."""

    def __init__(self):
        self.visible = None
        self.requested = None
        self.retry_at = 0
        self.retry_delay = 1
        self.resync_at = 0

    def reconcile(self, should_show):
        now = time.monotonic()
        if should_show != self.requested:
            # A new workspace decision must not wait for the old command's retry.
            self.requested = should_show
            self.retry_at = 0
            self.retry_delay = 1
        if now < self.retry_at:
            return
        if self.visible == should_show and now < self.resync_at:
            return
        command = "show" if should_show else "hide"
        try:
            subprocess.run(
                ["stillwave", command], check=True, capture_output=True, text=True,
                # stillwave itself allows five seconds for an IPC acknowledgement.
                timeout=6,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            detail = str(exc)
            if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
                detail = exc.stderr.strip()
            self.visible = None
            print(
                f"stillwave {command} failed: {detail}; retrying in {self.retry_delay}s",
                file=sys.stderr, flush=True,
            )
            self.retry_at = time.monotonic() + self.retry_delay
            self.retry_delay = min(self.retry_delay * 2, 30)
        else:
            if self.visible != should_show:
                print(f"stillwave {command}", flush=True)
            self.visible = should_show
            self.retry_at = 0
            self.retry_delay = 1
            # Commands are idempotent. Reapply occasionally so a restarted
            # stillwave receives the current state even without workspace events.
            self.resync_at = time.monotonic() + 5


def main():
    for command in ("hyprctl", "stillwave"):
        if not shutil.which(command):
            raise RuntimeError(f"Required command not found: {command}")
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not signature or not runtime:
        raise RuntimeError("Run this script inside your Hyprland session")
    path = Path(runtime) / "hypr" / signature / ".socket2.sock"
    desired = False
    state_valid = False

    # Preserve the lock path so older and newer controllers cannot coexist.
    with (path.parent / "workspace-wallpaper.lock").open("a") as lock, \
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as events:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("A wallpaper controller is already running") from None
        events.connect(str(path))
        wallpaper = WallpaperVisibility()

        def refresh():
            nonlocal desired, state_valid
            try:
                state = workspace_state(hypr_json("monitors"), hypr_json("clients"))
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration) as exc:
                print(f"Could not check workspace: {exc}", file=sys.stderr)
                # Fail closed by hiding, never by terminating the renderer.
                desired = False
                state_valid = False
            else:
                desired = state[-1]
                state_valid = True
            wallpaper.reconcile(desired)

        refresh()
        pending = b""
        while True:
            # Retry commands and resync even without Hyprland events.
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
