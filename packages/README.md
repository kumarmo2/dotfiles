# Explicit pacman packages

This snapshot targets **CachyOS, x86_64, with similar hardware**. The manifests
contain package names, not pinned versions or dependency-only packages.
“Explicit” is pacman's installation-reason flag: installer-selected packages can
appear here even if you never personally installed them.

## Usage

From the dotfiles checkout on the **source machine**, capture/update both lists:

```bash
bash bin/pacman-packages.sh export
```

Review and commit the script and `packages/` directory, then copy/clone them onto
the destination. Installation reads these saved files; it never exports the
new machine's package selection. Paths are resolved relative to the script, so
you can invoke it from any working directory.

On the **destination**, update the system normally first (for example, using
`sudo pacman -Syu`), then preview and install:

```bash
# Repository packages only (default).
bash bin/pacman-packages.sh install --dry-run
bash bin/pacman-packages.sh install

# Opt in to AUR/foreign packages as well.
bash bin/pacman-packages.sh install --aur --dry-run
bash bin/pacman-packages.sh install --aur
```

Normal confirmation prompts stay enabled. Do not run the whole script with sudo
when using `--aur`: the repository phase uses sudo when necessary, while AUR
builds run as your normal user. An existing **paru** (preferred) or **yay** is
required only when installing a nonempty foreign list. Helpers are never
bootstrapped automatically. Review AUR build files before approving them.

`--dry-run` only prints commands: no installation, network requests, repository
availability checks, or sudo authentication. If neither helper exists, its AUR
command illustrates using paru. Actual installation checks repository targets
against the target's existing local sync databases before installing anything.
The script never runs `pacman -Sy` or performs an implicit system-wide upgrade.

## Manifests

- `pacman-explicit.txt`: sorted output of `pacman -Qqen` (explicit native packages).
- `pacman-foreign-explicit.txt`: sorted output of `pacman -Qqem` (explicit foreign
  packages); ignored entirely unless `--aur` is supplied.

You can edit these lists before installing. Use one package name per line;
blank lines and lines starting with `#` are allowed. Running `export` replaces
both lists with the source machine's current selection, losing manual exclusions.

## Automatic repository-package tracking

Enable this **on the source machine**, as your normal user (not with sudo):

```bash
# Inspect the hook without changing /etc.
bash bin/pacman-packages.sh install-hook --dry-run

# Uses sudo only to install the root-owned hook configuration.
bash bin/pacman-packages.sh install-hook
```

This installs `/etc/pacman.d/hooks/95-dotfiles-pacman-explicit.hook` for the
current user and absolute checkout path. After a successful install/upgrade,
pacman passes transaction package names to the script's `record` action. It:

- Adds only changed packages that are now **explicit and native**, according to
  `pacman -Qqen`; dependency-only and AUR/foreign packages are excluded.
- Appends missing names once, preserving existing entries, order, and comments.
  Existing entries are never removed; the foreign list is never changed.
- Drops root privileges with `/usr/bin/runuser` **before** executing the script
  in your checkout. Manifest files remain owned by you.
- Locks manifest updates and replaces the repository list atomically. If there
  are no additions, the list is not rewritten.

This is add-only tracking, not a full snapshot refresh: unrelated installed
packages are not imported. Uninstalls do not prune the list. `pacman -D
--asexplicit` changes and skipped `--needed` targets do not trigger a transaction
hook. A missing entry can return if you subsequently upgrade that explicit
package. Use `export` when you intentionally want a fresh full snapshot.

Keep this checkout at its registered path and accessible to your user. An
unavailable checkout or tracking error is reported after the transaction and
does not roll back installed packages. The installer refuses to overwrite an
existing hook with different contents. No Git commits are made automatically.

To disable tracking:

```bash
sudo rm /etc/pacman.d/hooks/95-dotfiles-pacman-explicit.hook
```

## Idempotence and limitations

- Both installation commands use `--needed`: up-to-date packages are skipped.
  Older installed versions may be upgraded to the repositories' current versions.
- Dependencies are resolved automatically, not recorded as explicit selections.
- There is no removal/pruning step; unrelated packages are left alone. Package
  conflicts or replacements may still require your decision at a package-manager
  prompt. Failed installs are not rolled back; resolve the error and re-run.
- Matching repositories must already be enabled. This snapshot includes CachyOS
  packages and hardware-specific selections (kernels, AMD microcode, NVIDIA
  drivers). Review it even for similar hardware; do not replay it blindly on
  plain Arch or another architecture. Missing targets are errors, not silently
  skipped, and no repositories are added automatically.
- Foreign does **not** necessarily mean available from AUR. Removed AUR packages
  and local builds require their original package archives or build sources.
  The helper reports these failures; repository packages may already have been
  installed by that point.
- This restores a package selection, not exact system state: no version pins,
  configuration restoration, services, user data, or guarantees about rebuilding
  `-git` packages at new upstream commits.
