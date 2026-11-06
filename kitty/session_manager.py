"""Tmux-like live sessions, with optional session files and no background server.

Uses Kitty's native window/tab session labels and focus history, plus an fzf UI.
The small adapter depends on Kitty's internal Python APIs, like resize_split.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Iterable, Sequence

from kitty import session as native_session
from kittens.tui.handler import result_handler
from kitty.constants import config_dir
from kitty.launch import launch, parse_launch_args
from kitty.session import append_to_session_history, switch_to_session

if TYPE_CHECKING:
    from kitty.boss import Boss
    from kitty.window import Window


def session_names(names: Iterable[str]) -> list[str]:
    return sorted(set(names), key=lambda name: (name.casefold(), name))


def cycle_target(names: Iterable[str], current: str, step: int) -> str | None:
    """Cycle through live groups, including the unnamed startup group."""
    if step not in (-1, 1):
        raise ValueError("Session cycle step must be -1 or 1")
    ordered = session_names(names)
    if not ordered:
        return None
    if current not in ordered:
        return ordered[0] if step == 1 else ordered[-1]
    return ordered[(ordered.index(current) + step) % len(ordered)]


def previous_target(names: Iterable[str], current: str, history: Sequence[str]) -> str | None:
    """Choose the last live session, skipping entries for sessions already closed."""
    live = set(names)
    return next((name for name in reversed(history) if name in live and name != current), None)


def window_session(window: Window) -> str:
    tab = window.tabref()
    return window.created_in_session_name or (tab.created_in_session_name if tab else "")


def loaded_session_names(boss: Boss) -> list[str]:
    # Kitty's all_loaded_session_names intentionally excludes unnamed windows.
    return session_names(window_session(w) for w in boss.all_windows if w.tabref() is not None)


def session_history(boss: Boss) -> list[str]:
    # Seed history from live focus timestamps, including startup tabs that existed
    # before this helper was loaded. Explicit navigation history takes precedence.
    windows = sorted(boss.all_windows, key=lambda w: w.last_focused_at)
    return [window_session(w) for w in windows if w.tabref() is not None] + list(native_session.goto_session_history)


def switch_group(boss: Boss, name: str) -> bool:
    source = boss.active_session
    if not (name and switch_to_session(boss, name, only_if_actual_windows_present=True)):
        windows = [w for w in boss.all_windows if w.tabref() is not None and window_session(w) == name]
        if not windows:
            return False
        boss.set_active_window(max(windows, key=lambda w: w.last_focused_at), switch_os_window_if_needed=True)
    append_to_session_history(source)
    append_to_session_history(name)
    return True


def validate_name(raw: str) -> str:
    name = raw.strip()
    if not name or name in (".", "!") or not all(c.isprintable() for c in name):
        raise ValueError("Use a printable session name other than '.' or '!'.")
    return name


def start_session(boss: Boss, source_window_id: int, raw_name: str) -> None:
    if not raw_name.strip():  # The prompt also returns an empty string on Escape.
        return
    try:
        name = validate_name(raw_name)
        if source_window_id not in boss.window_id_map:
            return
        if switch_group(boss, name):
            return
        source = window_session(boss.window_id_map[source_window_id])
        opts, command = parse_launch_args([
            "--type=tab", "--cwd=current",
            f"--source-window=id:{source_window_id}", f"--next-to=id:{source_window_id}",
            f"--add-to-session={name}",
        ])
        window = launch(boss, opts, command)
        if window is not None:
            append_to_session_history(source)
            append_to_session_history(name)
            boss.refresh_active_tab_bar()
    except (OSError, ValueError) as error:
        boss.show_error("Cannot create session", str(error))


def saved_session_files(directory: Path | None = None) -> dict[str, Path]:
    directory = directory if directory is not None else Path(config_dir) / "sessions"
    return {path.stem: path for path in sorted(directory.glob("*.kitty-session")) if path.is_file()}


def pick_session(boss: Boss, source_window_id: int | None = None) -> None:
    window = boss.window_id_map.get(source_window_id) if source_window_id is not None else boss.active_window
    if window is None:
        return
    source_window_id = window.id
    current = boss.active_session
    live = set(loaded_session_names(boss))
    saved = saved_session_files()
    entries: list[tuple[str, str]] = [
        (name, (name or "Unassigned / startup tabs") + (
            " (current)" if name == current else "" if name in live else " (open)"
        ))
        for name in session_names(live | saved.keys())
    ]

    result: dict | None = None

    def collect(answer: dict | None, target_window_id: int, kitty: Boss) -> None:
        nonlocal result
        result = answer

    def after_removal(target_window_id: int, kitty: Boss) -> None:
        if result is None or source_window_id not in boss.window_id_map:
            return
        if not isinstance(result, dict):
            boss.show_error("Session picker", "Invalid picker response.")
            return
        if error := result.get("error"):
            boss.show_error("Session picker", str(error))
            return
        if isinstance(result.get("query"), str):
            start_session(boss, source_window_id, result["query"])
            return
        index = result.get("index")
        if type(index) is not int or not 0 <= index < len(entries):
            boss.show_error("Session picker", "Invalid session selection.")
            return
        choice = entries[index][0]
        if switch_group(boss, choice):
            return
        if path := saved.get(choice):
            source = boss.active_session
            boss.goto_session(str(path))
            if choice in loaded_session_names(boss):
                append_to_session_history(source)
                append_to_session_history(choice)
        else:
            boss.show_error("Session unavailable", "That session has closed. Open the picker again to refresh.")

    # Collect first, act only after the overlay is gone (like Kitty's get_line).
    boss.run_kitten_with_metadata(
        str(Path(config_dir) / "session_picker.py"),
        input_data=json.dumps({"entries": [label for _, label in entries]}),
        window=window, custom_callback=collect, action_on_removal=after_removal,
    )


def main(args: list[str]) -> None:
    pass


@result_handler(no_ui=True)
def handle_result(
    args: list[str], answer: object, target_window_id: int, boss: Boss
) -> None:
    if len(args) != 2 or args[1] not in ("pick", "last", "prev", "next"):
        raise ValueError("Usage: session_manager.py <pick|last|prev|next>")
    window = boss.window_id_map.get(target_window_id)
    if window is None:
        return
    action = args[1]
    if action == "pick":
        pick_session(boss, target_window_id)
    else:
        if action == "last":
            target = previous_target(
                loaded_session_names(boss), boss.active_session,
                session_history(boss),
            )
        else:
            target = cycle_target(
                loaded_session_names(boss), boss.active_session,
                -1 if action == "prev" else 1,
            )
        if target is not None and target != boss.active_session:
            switch_group(boss, target)
