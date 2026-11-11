import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("catalog", Path(__file__).with_name("catalog.py"))
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)


class CatalogTests(unittest.TestCase):
    def test_names_and_file_uri(self):
        video = Path("/tmp/goku blue.3840x2160.mp4")
        item = catalog.entry(video, Path("/tmp/a b.jpg"))
        self.assertEqual(item["name"], "Goku Blue")
        self.assertEqual(item["action"], str(video))
        self.assertEqual(item["imageUrl"], "file:///tmp/a%20b.jpg")

    def test_thumbnail_changes_when_video_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "video.mp4"
            video.write_bytes(b"one")
            first = catalog.thumbnail_path(video, Path(directory))
            video.write_bytes(b"changed size")
            self.assertNotEqual(first, catalog.thumbnail_path(video, Path(directory)))

    def test_catalog_lists_only_videos_and_publishes_before_generating(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            videos, cache = base / "videos", base / "cache"
            videos.mkdir()
            (videos / "b.mp4").touch()
            (videos / "a.webm").touch()
            (videos / "ignore.txt").touch()
            output = io.StringIO()

            def thumbnail(video, destination):
                # Both entries must already have been streamed before ffmpeg runs.
                self.assertEqual(len(output.getvalue().splitlines()), 2 if video.name == "a.webm" else 3)
                destination.touch()
                return True

            with patch.object(catalog, "CACHE_DIR", cache), \
                    patch.object(catalog, "make_thumbnail", side_effect=thumbnail), contextlib.redirect_stdout(output):
                self.assertEqual(catalog.main(videos), 0)
            entries = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertEqual([e["name"] for e in entries], ["A", "B", "A", "B"])
            self.assertTrue(entries[-1]["imageUrl"].startswith("file://"))

    def test_missing_directory_fails(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(catalog.main(Path(directory) / "missing"), 1)

    def test_relative_directory_fails(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(catalog.main("relative/path"), 1)


if __name__ == "__main__":
    unittest.main()
