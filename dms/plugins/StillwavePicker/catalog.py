#!/usr/bin/env python3
"""Stream wallpaper entries and cached thumbnails as newline-delimited JSON."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "stillwave-picker"
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}


def thumbnail_path(video, cache_dir):
    """Use the source identity and modification time to invalidate stale frames."""
    stat = video.stat()
    identity = f"{video}\0{stat.st_size}\0{stat.st_mtime_ns}"
    return cache_dir / (hashlib.sha256(os.fsencode(identity)).hexdigest() + ".jpg")


def display_name(video):
    name = re.sub(r"\.\d+x\d+$", "", video.stem, flags=re.IGNORECASE)
    return name.replace("-", " ").replace("_", " ").strip().title()


def entry(video, thumbnail=None):
    return {
        "id": str(video),
        "name": display_name(video),
        "comment": video.name,
        "icon": "material:movie",
        "action": str(video),
        "imageUrl": thumbnail.as_uri() if thumbnail else "",
    }


def make_thumbnail(video, destination):
    """Write atomically so an interrupted ffmpeg cannot leave a partial cache hit."""
    fd, temporary = tempfile.mkstemp(suffix=".jpg", dir=destination.parent)
    os.close(fd)
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-i", str(video), "-frames:v", "1", "-vf", "scale=480:-2",
             "-q:v", "4", temporary],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=30,
        )
        if result.returncode != 0 or os.path.getsize(temporary) == 0:
            print(f"Thumbnail failed for {video.name}: {result.stderr.strip()}", file=sys.stderr)
            return False
        os.replace(temporary, destination)
        return True
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Thumbnail failed for {video.name}: {error}", file=sys.stderr)
        return False
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def emit(item):
    print(json.dumps(item, ensure_ascii=True), flush=True)


def main(video_dir):
    video_dir = Path(video_dir).expanduser()
    if not video_dir.is_absolute():
        print(f"Wallpaper directory must be an absolute path: {video_dir}", file=sys.stderr)
        return 1
    video_dir = video_dir.resolve()
    if not video_dir.is_dir():
        print(f"Wallpaper directory not found: {video_dir}", file=sys.stderr)
        return 1
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    videos = sorted(
        (p for p in video_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS),
        key=lambda p: p.name.casefold(),
    )
    pending = []
    # Publish all videos immediately, then stream newly generated thumbnails.
    for video in videos:
        try:
            thumbnail = thumbnail_path(video, CACHE_DIR)
            cached = thumbnail.is_file() and thumbnail.stat().st_size > 0
            emit(entry(video, thumbnail if cached else None))
            if not cached:
                pending.append((video, thumbnail))
        except OSError as error:
            print(f"Cannot read {video}: {error}", file=sys.stderr)
    for video, thumbnail in pending:
        if make_thumbnail(video, thumbnail):
            emit(entry(video, thumbnail))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video_directory", help="directory containing wallpaper videos")
    sys.exit(main(parser.parse_args().video_directory))
