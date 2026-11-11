# Workspace-aware stillwave controller

Hyprland autostart launches a persistent FFmpeg renderer and the controller:

```sh
stillwave run --backend ffmpeg &
python3 ~/dotfiles/hypr/scripts/stillwave-controller.py
```

For manual testing, use the same commands inside Hyprland. Do not start a second
renderer if one is already running. FFmpeg support must be compiled into
stillwave; this backend supports muted playback only.

Requires Python 3, `hyprctl`, and `stillwave` on PATH. Uses the
existing stillwave configuration; it does not write configuration or autostart.

The focused monitor's active workspace determines visibility: empty sends
`stillwave show`; occupied sends `stillwave hide`. Open special-workspace windows
and pinned windows on that monitor also count as occupied. Stillwave's hide
unloads/unmaps playback while retaining contexts; show restarts from the beginning.
The controller never starts, terminates, or sends `quit` to the renderer.

An exclusive file lock rejects a second controller in the same Hyprland session.
Exiting the controller (Ctrl+C, SIGTERM, SIGHUP, or socket disconnection) leaves
stillwave running in its last visibility state. A workspace-query failure requests
hide until querying recovers. No desktop notifications are sent.

Visibility commands have a six-second timeout (stillwave's own acknowledgement
timeout is five seconds). Failed commands, including startup before the renderer
is ready, retry after 1, 2, 4, 8, 16, then 30 seconds. A successful command resets
the backoff; a changed desired state bypasses the previous command's backoff.
A one-second heartbeat services retries without workspace events. Successful
visibility is reapplied every five seconds so a manually restarted renderer
receives the current state. Repeated show/hide commands are idempotent; they do
not restart playback when visibility is unchanged.

Autostart appends renderer output to
`${XDG_STATE_HOME:-$HOME/.local/state}/workspace-wallpaper/stillwave.log`.
Failures and retries are reported in the controller's terminal output.

## Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s hypr/scripts/tests -v
```

19 tests cover occupancy, show/hide transitions, command failures and timeouts,
startup races, retry/backoff, periodic resynchronization, and renderer independence.
End-to-end tests use a temporary Unix socket and fake commands, not the desktop.
They cover workspace transitions, command recovery without events, duplicate
controllers, query-error recovery, SIGTERM, and socket disconnection. An independently
launched stand-in renderer stays alive when the controller exits. The fake
command PATH contains no `notify-send`, verifying it is not required.

## Historical startup latency baseline (before persistent renderer integration)

Measured locally with the configured 3840x2160 video, DP-1, and NVDEC:

| Measurement | Median | Samples |
| --- | ---: | ---: |
| Fresh Python interpreter (`python3 -c pass`) | 10.33 ms | 25 |
| Both `hyprctl` JSON queries and state calculation | 6.71 ms | 25 |
| Quiet-event debounce (`select`, configured 100 ms) | 100.01 ms | 10 |
| Spawn and reap a trivial process (`true`) | 0.43 ms | 25 |
| Direct stillwave launch to first submitted frame | 583.43 ms | 3 |
| Graceful stillwave shutdown | about 213 ms | 3 |

For the direct stillwave measurement, a Python parent launched
`stillwave run --log-level debug`, timestamped pipe output using a monotonic
clock, waited for `submitted frame #1`, and terminated/reaped the private process
group. First-frame samples were 580.81, 583.86, and 583.43 ms; spawning itself took
0.29–0.35 ms. This measures the debug log's frame-submission milestone, **not**
physical display presentation or end-to-end workspace-switch latency. Repeated
launches may benefit from warmed caches; results are machine/config dependent.

These measurements describe the old cold-start-per-workspace implementation,
not the new FFmpeg backend or show/hide latency. Renderer initialization is now
retained across workspace switches. Interpreter startup occurs only when the
controller starts. The event loop still waits 100 ms for a quiet event burst,
with draining bounded around 300 ms (the final select can extend it).

## MVP limitations

- One focused-workspace decision controls one stillwave invocation. Stillwave's
  configuration defaults to all outputs; this is not per-monitor playback control.
- The renderer is owned by autostart, not supervised or restarted by the controller.
  If stillwave exits, restart `stillwave run --backend ffmpeg` manually; the controller
  will resume sending visibility commands. Manual show/hide is overridden on resync.
- No automatic reconnect after Hyprland's event socket disconnects.
- Child output is appended without log rotation.
