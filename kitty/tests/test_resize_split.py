"""Run using: kitty +runpy 'import runpy; runpy.run_path("kitty/tests/test_resize_split.py", run_name="__main__")'"""

import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from kitty.layout.splits import Pair

kitten = runpy.run_path(str(Path(__file__).resolve().parents[1] / "resize_split.py"))
resize_request = kitten["resize_request"]
handle_result = kitten["handle_result"]


def split(one, two, horizontal=True):
    pair = Pair(horizontal)
    pair.one, pair.two = one, two
    return pair


class ResizeSplitTests(unittest.TestCase):
    def assert_divider_moves(self, root, group_id, direction, divider):
        for pair in root.self_and_descendants():
            pair.bias = 0.5
        request = resize_request(root, group_id, direction, 2)
        self.assertIsNotNone(request)
        horizontal, increment = request

        # Exercise Kitty's real resizing implementation, without a GUI.
        pair = root.pair_for_window(group_id)
        which = 1 if pair.one == group_id else 2
        changed = pair.modify_size_of_child(
            which, increment * 0.01, horizontal, SimpleNamespace(pairs_root=root)
        )
        self.assertTrue(changed)
        delta = -0.02 if direction in ("left", "up") else 0.02
        for pair in root.self_and_descendants():
            expected = 0.5 + delta if pair is divider else 0.5
            self.assertAlmostEqual(pair.bias, expected)

    def test_side_by_side_from_either_pane(self):
        root = split(1, 2)
        for group_id in (1, 2):
            for direction in ("left", "right"):
                with self.subTest(group_id=group_id, direction=direction):
                    self.assert_divider_moves(root, group_id, direction, root)

    def test_stacked_from_either_pane(self):
        root = split(1, 2, horizontal=False)
        for group_id in (1, 2):
            for direction in ("up", "down"):
                with self.subTest(group_id=group_id, direction=direction):
                    self.assert_divider_moves(root, group_id, direction, root)

    def test_mixed_nested_splits_on_both_sides(self):
        for nested_on_left in (True, False):
            nested = split(2, 3, horizontal=False)
            root = split(nested, 1) if nested_on_left else split(1, nested)
            for group_id in (2, 3):
                for direction in ("left", "right", "up", "down"):
                    with self.subTest(left=nested_on_left, group_id=group_id, direction=direction):
                        divider = root if direction in ("left", "right") else nested
                        self.assert_divider_moves(root, group_id, direction, divider)

    def test_same_axis_nesting_uses_nearest_divider(self):
        nested = split(1, 2)
        root = split(nested, 3)
        for group_id in (1, 2, 3):
            for direction in ("left", "right"):
                with self.subTest(group_id=group_id, direction=direction):
                    divider = root if group_id == 3 else nested
                    self.assert_divider_moves(root, group_id, direction, divider)

    def test_missing_divider_does_nothing(self):
        self.assertIsNone(resize_request(split(1, None), 1, "left", 2))
        self.assertIsNone(resize_request(split(1, 2), 1, "up", 2))
        self.assertIsNone(resize_request(split(1, 2), 99, "left", 2))

    def test_invalid_requests_are_rejected(self):
        for direction, cells in (("invalid", 2), ("left", 0), ("down", -1)):
            with self.subTest(direction=direction, cells=cells):
                with self.assertRaises(ValueError):
                    resize_request(split(1, 2), 1, direction, cells)

    def test_redundant_pair_is_skipped(self):
        redundant = split(None, 2)
        root = split(1, redundant)
        self.assert_divider_moves(root, 2, "left", root)

    def make_target(self, layout_name="splits", group_id=2):
        tab = SimpleNamespace(
            current_layout=SimpleNamespace(name=layout_name, pairs_root=split(1, 2)),
            windows=SimpleNamespace(group_for_window=Mock(return_value=SimpleNamespace(id=group_id))),
            resize_window_by=Mock(),
        )
        window = SimpleNamespace(id=101, tabref=lambda: tab)
        boss = SimpleNamespace(window_id_map={101: window}, active_tab=object())
        return tab, window, boss

    def test_handler_resizes_target_group_without_changing_focus(self):
        tab, window, boss = self.make_target()
        active_tab = boss.active_tab
        handle_result(["resize_split.py", "left", "2"], None, window.id, boss)
        tab.resize_window_by.assert_called_once_with(window.id, 2, True)
        tab.windows.group_for_window.assert_called_once_with(window)
        self.assertIs(boss.active_tab, active_tab)
        self.assertTrue(handle_result.no_ui)

    def test_handler_ignores_other_layouts_and_missing_targets(self):
        tab, window, boss = self.make_target(layout_name="stack")
        handle_result(["resize_split.py", "right", "2"], None, window.id, boss)
        tab.resize_window_by.assert_not_called()
        handle_result(["resize_split.py", "right", "2"], None, 999, boss)
        window.tabref = lambda: None
        handle_result(["resize_split.py", "right", "2"], None, window.id, boss)
        tab.resize_window_by.assert_not_called()

    def test_handler_ignores_missing_groups_and_dividers(self):
        tab, window, boss = self.make_target(group_id=99)
        handle_result(["resize_split.py", "left", "2"], None, window.id, boss)
        tab.windows.group_for_window.return_value = None
        handle_result(["resize_split.py", "left", "2"], None, window.id, boss)
        tab.resize_window_by.assert_not_called()

    def test_handler_rejects_invalid_arguments(self):
        tab, window, boss = self.make_target()
        for extra in ([], ["left"], ["invalid", "2"], ["left", "0"], ["left", "oops"]):
            with self.subTest(args=extra):
                with self.assertRaises(ValueError):
                    handle_result(["resize_split.py", *extra], None, window.id, boss)
        tab.resize_window_by.assert_not_called()


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)
