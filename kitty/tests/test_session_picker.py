"""fzf protocol tests; no GUI or real session changes."""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from kittens.runner import create_kitten_handler

KITTY_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("kitty_fzf_picker", KITTY_DIR / "session_picker.py")
picker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(picker)


class FzfProtocolTests(unittest.TestCase):
    def setUp(self):
        self.entries = ["Unassigned / startup tabs", "project notes (current)", "dots (open)"]

    def test_enter_selects_by_opaque_index_not_annotation_or_query(self):
        self.assertEqual(picker.parse_result(0, b"proj\0\0" + b"1\tproject notes (current)\0", self.entries), {"index": 1})
        self.assertEqual(picker.parse_result(0, b"\0\0" + b"0\tUnassigned / startup tabs\0", self.entries), {"index": 0})

    def test_enter_without_match_returns_typed_name(self):
        self.assertEqual(picker.parse_result(1, b"new project\0\0", self.entries), {"query": "new project"})
        self.assertEqual(picker.parse_result(1, b"\0\0", []), {"query": ""})

    def test_ctrl_n_uses_query_even_when_an_existing_session_matches(self):
        self.assertEqual(picker.parse_result(0, b"proj\0ctrl-n\0" + b"1\tproject notes (current)\0", self.entries), {"query": "proj"})
        self.assertEqual(picker.parse_result(1, b"new\0ctrl-n\0", []), {"query": "new"})

    def test_unicode_and_spaces_are_preserved(self):
        query = " notes \u2603 "
        self.assertEqual(picker.parse_result(1, (query + "\0\0").encode(), []), {"query": query})

    def test_escape_is_always_cancellation(self):
        self.assertIsNone(picker.parse_result(130, b"typed name\0\0", self.entries))

    def test_errors_and_malformed_or_unknown_records_are_rejected(self):
        for code, output in (
            (2, b""), (0, b""), (0, b"\xff\0\0"),
            (0, b"\0\0-1\tanything\0"), (0, b"\0\0" + b"99\tfake\0"),
            (0, b"\0\0" + b"1\tforged label\0"), (0, b"q\0bad-key\0"),
            (1, b"q\0\0selected\0"), (0, b"q\0\0a\0b\0"),
        ):
            with self.subTest(code=code, output=output):
                self.assertIn("error", picker.parse_result(code, output, self.entries))

    def test_display_sanitization_keeps_control_characters_out_of_records(self):
        self.assertEqual(picker.display_record(1, "name\twith\ncontrols\x1b\0"), "1\tname?with?controls??")

    def test_fzf_is_invoked_without_shell_and_with_isolated_defaults(self):
        result = subprocess.CompletedProcess([], 1, b"new session\0\0")
        with patch.dict(os.environ, {"FZF_DEFAULT_OPTS": "--filter=x", "FZF_DEFAULT_OPTS_FILE": "/tmp/untrusted"}):
            with patch.object(picker.subprocess, "run", return_value=result) as run:
                self.assertEqual(picker.run_fzf(self.entries), {"query": "new session"})
                argv = run.call_args.args[0]
                kwargs = run.call_args.kwargs
                self.assertEqual(argv[0], "fzf")
                self.assertIn("--print-query", argv)
                self.assertIn("--expect=ctrl-n", argv)
                self.assertNotIn("FZF_DEFAULT_OPTS", kwargs["env"])
                self.assertNotIn("FZF_DEFAULT_OPTS_FILE", kwargs["env"])
                self.assertNotIn("shell", kwargs)
                self.assertEqual(kwargs["stdout"], subprocess.PIPE)
                self.assertTrue(kwargs["input"].endswith(b"\0"))
                self.assertIn("FZF_DEFAULT_OPTS", os.environ)

    @unittest.skipUnless(shutil.which("fzf"), "fzf is not installed")
    def test_real_fzf_searches_labels_after_hiding_internal_indices(self):
        with patch.object(picker.subprocess, "run", return_value=subprocess.CompletedProcess([], 130, b"")) as run:
            picker.run_fzf(self.entries)
            argv = run.call_args.args[0]
            kwargs = run.call_args.kwargs
        result = subprocess.run(argv + ["--filter=dots"], **kwargs)
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"2\tdots (open)\0", result.stdout)
        hidden_id = subprocess.run(argv + ["--filter=2"], **kwargs)
        self.assertEqual(hidden_id.returncode, 1)

    def test_missing_fzf_and_os_errors_are_reported(self):
        for error in (FileNotFoundError(), OSError("cannot execute")):
            with patch.object(picker.subprocess, "run", side_effect=error):
                self.assertIn("error", picker.run_fzf([]))

    def test_main_reads_payload_and_reports_invalid_input(self):
        with patch.object(picker.sys, "stdin", io.StringIO(json.dumps({"entries": self.entries}))):
            with patch.object(picker, "run_fzf", return_value={"index": 0}) as run:
                self.assertEqual(picker.main([]), {"index": 0})
                run.assert_called_once_with(self.entries)
        for payload in ("{", "{}", '{"entries": [1]}'):
            with patch.object(picker.sys, "stdin", io.StringIO(payload)):
                self.assertIn("error", picker.main([]))

    def test_kitty_loads_ui_and_controller_with_correct_metadata(self):
        self.assertFalse(create_kitten_handler(str(KITTY_DIR / "session_picker.py"), []).no_ui)
        self.assertTrue(create_kitten_handler(str(KITTY_DIR / "session_manager.py"), ["pick"]).no_ui)


if __name__ == "__main__":
    unittest.main(argv=[__file__], verbosity=2)
