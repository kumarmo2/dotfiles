#!/usr/bin/env bash
# Bash 3.2 compatible (including the Bash shipped with macOS).
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO_DIR=$(cd -- "$SCRIPT_DIR/../.." && pwd -P)
manifest="$SCRIPT_DIR/symlinks.conf"
dry_run=false

usage() {
    printf '%s\n' \
        'Usage: setup-symlinks.sh [--dry-run] [--config FILE] [--help]' \
        '' \
        'Create the links listed in symlinks.conf under XDG_CONFIG_HOME (~/.config).' \
        'Existing correct links are unchanged; conflicts and missing sources are' \
        'reported and preserved. Exit 1 if any entry cannot be installed.' \
        '--dry-run      Check and report without changing anything.' \
        '--config FILE  Read another manifest (paths remain repo-relative).'
}
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
while (( $# )); do
    case "$1" in
        --dry-run) dry_run=true; shift ;;
        --config)
            (( $# >= 2 )) || die '--config requires a file'
            manifest=$2; shift 2 ;;
        --help|-h) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
[[ -f $manifest && -r $manifest ]] || die "Cannot read manifest: $manifest"
config_dir=${XDG_CONFIG_HOME:-"$HOME/.config"}
[[ $config_dir == /* ]] || die 'XDG_CONFIG_HOME must be an absolute path'
# Remove trailing slashes, but preserve /.
while [[ $config_dir != / && $config_dir == */ ]]; do config_dir=${config_dir%/}; done
case "$(uname -s)" in
    Linux) platform=linux ;;
    Darwin) platform=macos ;;
    *) die 'Supported platforms: Linux and macOS' ;;
esac

valid_path() {
    case "$1" in
        ''|/*|*/|*//*|.|..|./*|../*|*/./*|*/../*|*/.|*/..) return 1 ;;
    esac
}

sources=()
destinations=()
actions=()
entry_count=0
line_number=0
# Parse as data, never source or eval the manifest.
while IFS= read -r line || [[ -n $line ]]; do
    line_number=$((line_number + 1))
    line=${line%%#*}
    read -r entry_platform source destination extra <<< "$line"
    [[ -n $entry_platform ]] || continue
    [[ -n $source && -n $destination && -z $extra ]] || die "Invalid entry at $manifest:$line_number"
    case "$entry_platform" in all|linux|macos) ;; *) die "Invalid platform at $manifest:$line_number" ;; esac
    valid_path "$source" && valid_path "$destination" || die "Unsafe path at $manifest:$line_number"
    [[ $entry_platform == all || $entry_platform == "$platform" ]] || continue
    # Overlapping directory/file mappings would make results order-dependent.
    for previous in "${destinations[@]+"${destinations[@]}"}"; do
        [[ $destination != "$previous" && $destination != "$previous/"* && $previous != "$destination/"* ]] || die "Overlapping destinations: $previous and $destination"
    done
    sources+=("$source")
    destinations+=("$destination")
    entry_count=$((entry_count + 1))
done < "$manifest"

# Check all entries before creating anything. Never traverse a symlinked parent
# beneath the config root: it could redirect writes to unrelated files.
errors=0
for ((i=0; i<entry_count; i++)); do
    source="$REPO_DIR/${sources[i]}"
    destination="$config_dir/${destinations[i]}"
    action=create
    reason=''
    if [[ ! -e $source ]]; then
        reason='missing source'
    else
        parent=${destination%/*}
        while :; do
            if [[ $parent == "$config_dir" || $parent == / ]]; then
                if [[ ( -e $parent || -L $parent ) && ! -d $parent ]]; then reason='config root is not a directory'; fi
                break
            fi
            if [[ -L $parent || ( -e $parent && ! -d $parent ) ]]; then
                reason="conflicting parent: $parent"; break
            fi
            parent=${parent%/*}
            [[ -n $parent ]] || parent=/
        done
        if [[ -z $reason ]]; then
            if [[ -L $destination && $destination -ef $source ]]; then
                action=unchanged
            elif [[ -e $destination || -L $destination ]]; then
                reason='destination already exists'
            fi
        fi
    fi
    if [[ -n $reason ]]; then
        action=skip
        errors=$((errors + 1))
        printf 'SKIP %s (%s)\n' "$destination" "$reason" >&2
    elif [[ $action == unchanged ]]; then
        printf 'UNCHANGED %s\n' "$destination"
    else
        printf 'LINK %s -> %s\n' "$destination" "$source"
    fi
    actions+=("$action")
done

created=0
if ! $dry_run; then
    for ((i=0; i<entry_count; i++)); do
        [[ ${actions[i]} == create ]] || continue
        source="$REPO_DIR/${sources[i]}"
        destination="$config_dir/${destinations[i]}"
        # Recheck so a newly-created directory is never treated as an ln target.
        if [[ -e $destination || -L $destination ]]; then
            printf 'SKIP %s (destination appeared after preflight)\n' "$destination" >&2
            errors=$((errors + 1))
            continue
        fi
        if mkdir -p -- "${destination%/*}" && ln -s -- "$source" "$destination"; then
            created=$((created + 1))
        else
            printf 'ERROR creating %s\n' "$destination" >&2
            errors=$((errors + 1))
        fi
    done
fi
printf 'Summary: %s created, %s problems; dry-run=%s\n' "$created" "$errors" "$dry_run"
(( errors == 0 ))
