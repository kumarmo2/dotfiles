"""Move Kitty split dividers in screen directions, independent of focus.

This no-UI kitten uses Kitty's internal split tree to identify which side
of the nearest divider the target pane occupies. Resizing still goes through
Kitty's normal resize API, preserving its sizing constraints and focus.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from kittens.tui.handler import result_handler

if TYPE_CHECKING:
    from kitty.boss import Boss
    from kitty.layout.splits import Pair


DIRECTIONS = {
    "left": (True, -1),
    "right": (True, 1),
    "up": (False, -1),
    "down": (False, 1),
}


def resize_request(
    root: Pair, group_id: int, direction: str, cells: int
) -> tuple[bool, int] | None:
    """Translate divider movement into Kitty's signed pane-size increment."""
    if direction not in DIRECTIONS or cells < 1:
        raise ValueError("Expected left/right/up/down and a positive cell count")

    horizontal, movement = DIRECTIONS[direction]
    pair = root.pair_for_window(group_id)
    child = group_id
    while pair is not None:
        if pair.horizontal == horizontal and not pair.is_redundant:
            # Growing the first child moves the divider right/down;
            # growing the second child moves the same divider left/up.
            increment = movement * cells
            if pair.two == child:
                increment = -increment
            return horizontal, increment
        child = pair
        pair = pair.parent(root)
    return None


def main(args: list[str]) -> None:
    pass


@result_handler(no_ui=True)
def handle_result(
    args: list[str], answer: object, target_window_id: int, boss: Boss
) -> None:
    if len(args) != 3:
        raise ValueError("Usage: resize_split.py <left|right|up|down> <cells>")

    direction, cells = args[1], int(args[2])
    if direction not in DIRECTIONS or cells < 1:
        raise ValueError("Expected left/right/up/down and a positive cell count")

    window = boss.window_id_map.get(target_window_id)
    if window is None:
        return
    tab = window.tabref()
    if tab is None or tab.current_layout.name != "splits":
        return
    group = tab.windows.group_for_window(window)
    if group is None:
        return

    request = resize_request(tab.current_layout.pairs_root, group.id, direction, cells)
    if request is not None:
        horizontal, increment = request
        tab.resize_window_by(window.id, increment, horizontal)
