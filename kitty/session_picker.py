"""Interactive fzf overlay; session actions run in session_manager after removal."""

from __future__ import annotations

import json
import os
import subprocess
import sys


def display_record(index: int, label: str) -> str:
    # Keep arbitrary live/preset names as data, not terminal control sequences.
    label = "".join(c if c.isprintable() else "?" for c in label)
    return f"{index}\t{label}"


def parse_result(code: int, output: bytes, entries: list[str]) -> dict | None:
    if code == 130:
        return None
    if code not in (0, 1):
        return {"error": f"fzf exited with status {code}."}
    try:
        fields = output.decode("utf-8").split("\0")
        if fields[-1] == "":
            fields.pop()
        if len(fields) not in (2, 3):
            raise ValueError
        query, key = fields[:2]
        if key not in ("", "ctrl-n"):
            raise ValueError
        if key == "ctrl-n" or len(fields) == 2:
            return {"query": query}
        if code != 0:
            raise ValueError
        record = fields[2]
        index = int(record.split("\t", 1)[0])
        if not 0 <= index < len(entries) or record != display_record(index, entries[index]):
            raise ValueError
        return {"index": index}
    except (UnicodeError, ValueError, IndexError):
        return {"error": "Invalid response from fzf."}


def run_fzf(entries: list[str]) -> dict | None:
    env = os.environ.copy()
    # Defaults may change bindings, output framing, or run arbitrary previews.
    # Isolate this invocation without modifying the user's shell configuration.
    env.pop("FZF_DEFAULT_OPTS", None)
    env.pop("FZF_DEFAULT_OPTS_FILE", None)
    command = [
        "fzf", "--sync", "--read0", "--print0", "--print-query", "--expect=ctrl-n",
        "--delimiter=\t", "--with-nth=2..", "--no-multi",
        "--layout=reverse", "--border=rounded", "--info=inline", "--prompt=Session > ",
        "--header=Enter: switch/open (no match: create) | Ctrl-N: create typed name | Esc: cancel",
        "--color=bg:#282828,bg+:#32302f,fg:#d4be98,fg+:#ddc7a1,hl:#d8a657,hl+:#e9b143,prompt:#a9b665,pointer:#d8a657,marker:#d8a657,border:#7c6f64,header:#a89984",
    ]
    data = "".join(display_record(index, label) + "\0" for index, label in enumerate(entries)).encode("utf-8")
    try:
        result = subprocess.run(command, input=data, stdout=subprocess.PIPE, env=env)
    except FileNotFoundError:
        return {"error": "fzf was not found. Install fzf and ensure it is on Kitty's PATH."}
    except OSError as error:
        return {"error": str(error)}
    return parse_result(result.returncode, result.stdout, entries)


def main(args: list[str]) -> dict | None:
    try:
        entries = json.load(sys.stdin)["entries"]
        if not isinstance(entries, list) or not all(isinstance(label, str) for label in entries):
            raise ValueError("Invalid session list")
    except (ValueError, KeyError, TypeError) as error:
        return {"error": f"Cannot read session list: {error}"}
    return run_fzf(entries)


def handle_result(args: list[str], answer: object, target_window_id: int, boss: object) -> None:
    # The controller supplies both the collection and post-removal callbacks.
    pass
