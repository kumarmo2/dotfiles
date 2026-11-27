# XDG config symlinks

From a fresh checkout, preview and then install:

```bash
bash scripts/bash/setup-symlinks.sh --dry-run
bash scripts/bash/setup-symlinks.sh
```

The script supports Linux and macOS, including macOS's Bash 3.2. It finds the
checkout relative to itself and uses `${XDG_CONFIG_HOME:-$HOME/.config}`.
XDG_CONFIG_HOME must be absolute. No sudo or package installation is involved.

## Configure the list

Edit `scripts/bash/symlinks.conf`. Each entry has three whitespace-separated fields:

```text
# platform source-relative-to-repo destination-relative-to-XDG-config
all fish fish
linux dms/plugins/StillwavePicker dms/plugins/StillwavePicker
# linux rofi rofi
```

Platforms are `all`, `linux`, and `macos`. Uncomment rofi or waybar to enable
those links. Herdr and tmux are deliberately excluded. Individual entry paths
cannot contain whitespace, `#`, absolute paths, or `.`/`..` components; the
checkout and XDG root themselves may contain spaces. Overlapping destinations
are rejected. Entries are parsed as data, not executed as shell code.
Use `--config FILE` for an alternative manifest.

## Safety and repeated runs

- Correct symlinks are left unchanged, including equivalent relative links.
- Missing destinations get symlinks, with parent directories created as needed.
- Existing files, directories, wrong links, and dangling links are preserved.
- Missing sources are reported; no broken links are created.
- Symlinked parents beneath the XDG root are treated as conflicts to avoid
  writing through them. The XDG root itself may be a directory symlink.
- The complete manifest is validated and entries checked before creating links.
  Conflicting/missing entries are skipped; other valid entries are still applied.
- Exit status is 1 for conflicts, missing sources, invalid input, or creation
  failures; otherwise 0. Dry-run performs the same checks without writing.
- Commenting out/removing an entry does not remove an existing link.

This only recreates the selected XDG config links, not home-level dotfiles,
service enablement, application dependencies, or the DankMaterialShell alias.
Whole-directory links let applications write into the checkout. Some configs
still assume `~/dotfiles` or `~/.config`; the script does not rewrite those paths.
Run without concurrent changes to the destination directories.

## Tests

```bash
bash -n scripts/bash/setup-symlinks.sh
python3 scripts/bash/test-setup-symlinks.py
```

Tests use a temporary checkout, HOME, and XDG root. Platform selection is tested
with mocked `uname` results; native macOS/Bash 3.2 testing is still recommended.
