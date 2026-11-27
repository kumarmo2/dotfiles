#!/usr/bin/env python3
"""Isolated bootstrap tests; never use the real HOME or XDG directory."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class SetupSymlinksTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="symlink tests ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "dot files"
        scripts = self.repo / "scripts/bash"
        scripts.mkdir(parents=True)
        self.script = scripts / "setup-symlinks.sh"
        shutil.copyfile(Path(__file__).with_name("setup-symlinks.sh"), self.script)
        self.manifest = scripts / "symlinks.conf"
        self.manifest.write_text("all fish fish\nall bat/config bat/config\n")
        (self.repo / "fish").mkdir()
        (self.repo / "bat").mkdir()
        (self.repo / "bat/config").write_text('test\n')
        self.config = self.root / "config space"
        self.env = dict(os.environ, HOME=str(self.root / "home"),
                        XDG_CONFIG_HOME=str(self.config))

    def run_script(self, *args, status=0):
        result = subprocess.run(["bash", str(self.script), *args], env=self.env,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def test_creation_idempotency_and_relative_link(self):
        self.run_script()
        self.assertEqual((self.config / "fish").resolve(), self.repo / "fish")
        self.assertEqual((self.config / "bat/config").resolve(), self.repo / "bat/config")
        inode = (self.config / "fish").lstat().st_ino
        self.run_script()
        self.assertEqual((self.config / "fish").lstat().st_ino, inode)
        (self.config / "fish").unlink()
        (self.config / "fish").symlink_to(os.path.relpath(self.repo / "fish", self.config))
        self.assertIn("UNCHANGED", self.run_script().stdout)

    def test_dry_run(self):
        self.run_script("--dry-run")
        self.assertFalse(self.config.exists())

    def test_conflicts(self):
        for kind in ("file", "directory", "dangling", "different"):
            with self.subTest(kind=kind):
                self.config.mkdir(exist_ok=True)
                target = self.config / "fish"
                if kind == "file":
                    target.write_text("keep")
                elif kind == "directory":
                    target.mkdir()
                else:
                    target.symlink_to(self.root / ("missing" if kind == "dangling" else "dot files"))
                before = target.lstat()
                self.run_script(status=1)
                self.assertEqual(before.st_ino, target.lstat().st_ino)
                if target.is_symlink() or target.is_file():
                    target.unlink()
                else:
                    target.rmdir()

    def test_missing_source_and_parent_symlink(self):
        self.manifest.write_text("all missing missing\nall bat/config bat/config\n")
        outside = self.root / "outside"
        outside.mkdir()
        self.config.mkdir()
        (self.config / "bat").symlink_to(outside)
        self.run_script(status=1)
        self.assertFalse((self.config / "missing").is_symlink())
        self.assertEqual(list(outside.iterdir()), [])

    def test_platforms_and_comments(self):
        self.manifest.write_text("all fish fish\nlinux bat/config linux\nmacos bat/config macos\n# all bat/config disabled\n")
        # Mock uname to exercise both branches on any host.
        bindir = self.root / "bin"
        bindir.mkdir()
        uname = bindir / "uname"
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        for name, selected, skipped in (("Linux", "linux", "macos"), ("Darwin", "macos", "linux")):
            uname.write_text("#!/bin/sh\nprintf '%s\\n' " + name + "\n")
            uname.chmod(0o755)
            self.run_script()
            self.assertTrue((self.config / selected).is_symlink())
            self.assertFalse((self.config / skipped).is_symlink())
            self.assertFalse((self.config / "disabled").exists())
            shutil.rmtree(self.config)

    def test_invalid_manifest_preflight(self):
        for entry in ("all fish ../escape", "unknown fish fish", "all fish fish extra", "all fish fish/nested"):
            self.manifest.write_text("all fish fish\n" + entry + "\n")
            self.run_script(status=1)
            self.assertFalse(self.config.exists())

    def test_empty_manifest_and_xdg_fallback(self):
        self.manifest.write_text("# empty\n")
        self.run_script()
        self.assertFalse(self.config.exists())
        self.manifest.write_text("all fish fish\n")
        self.env.pop("XDG_CONFIG_HOME")
        self.run_script()
        self.assertTrue((Path(self.env["HOME"]) / ".config/fish").is_symlink())
        self.env["XDG_CONFIG_HOME"] = "relative"
        self.run_script(status=1)


if __name__ == "__main__":
    unittest.main()
