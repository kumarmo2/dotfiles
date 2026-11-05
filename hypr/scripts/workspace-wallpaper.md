# Workspace-aware stillwave controller

Run manually inside Hyprland:

```sh
python3 ~/dotfiles/hypr/scripts/workspace-wallpaper-notify.py
```

Requires Python 3, `hyprctl`, `notify-send`, and `stillwave` on PATH. Uses the
existing stillwave configuration; it does not write configuration or autostart.

The focused monitor's active workspace determines whether `stillwave run`
should run. Open special-workspace windows and pinned windows on that monitor
also count as occupied. Switching between two empty workspaces keeps the same
child; switching between occupied workspaces does not repeatedly stop it.

The controller owns only its child process group, rejects a second controller
in the same Hyprland session, and cleans up on Ctrl+C, SIGTERM, SIGHUP, or socket
disconnection. A workspace-query failure stops playback until querying recovers.
Unexpected child exits and launch errors retry after 5, 10, 20, 40, then 60
seconds; 30 seconds of healthy runtime resets the backoff. A one-second
heartbeat checks child health even without workspace events. Shutdown allows
five seconds before SIGKILL. Notification errors do not abort process control.

Child output is appended to
`${XDG_STATE_HOME:-$HOME/.local/state}/workspace-wallpaper/stillwave.log`.
Failures and retries are reported in the controller's terminal output.

## Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s hypr/scripts/tests -v
```

20 tests cover occupancy, lifecycle decisions, failed launches, retry/backoff,
forced shutdown, notification failures, and real child-process cleanup.
End-to-end tests use a temporary Unix socket and fake commands, not the desktop.
They cover workspace transitions, crash recovery without events, duplicate
controllers, query-error recovery, SIGTERM, and socket disconnection.

## Startup latency baseline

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

Most measured latency is inside stillwave startup, not Python. Interpreter
startup occurs only when the controller starts, not on each workspace switch.
The event loop intentionally waits 100 ms for a quiet event burst, with draining
bounded around 300 ms (the final select can extend it). A language port retaining
that debounce and cold-starting stillwave will retain those delays. Synchronous
notifications can also delay processing subsequent events if the notification
service is slow (up to the five-second timeout).

Future options to evaluate separately: reduce debounce; profile stillwave's
renderer/decoder initialization; or add a supported pause/resume/visibility API
so playback can stay initialized. None are implemented in this baseline.

## MVP limitations

- One focused-workspace decision controls one stillwave invocation. Stillwave's
  configuration defaults to all outputs; this is not per-monitor playback control.
- Pre-existing stillwave instances are not adopted or killed.
- No automatic reconnect after Hyprland's event socket disconnects.
- Child output is appended without log rotation.
