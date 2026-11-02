#!/usr/bin/env bash
# Replay an explicit package selection, not the source machine's full state.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PACKAGE_DIR="$SCRIPT_DIR/../packages"
REPO_FILE="$PACKAGE_DIR/pacman-explicit.txt"
FOREIGN_FILE="$PACKAGE_DIR/pacman-foreign-explicit.txt"

usage() {
    printf '%s\n' \
        'Usage: pacman-packages.sh export' \
        '       pacman-packages.sh install [--aur] [--dry-run]' \
        '       pacman-packages.sh install-hook [--dry-run]' \
        '       pacman-packages.sh record < transaction-package-names' \
        '       pacman-packages.sh --help' \
        '' \
        'export     Save explicit repository and foreign package names.' \
        'install    Install the saved repository selection with --needed.' \
        'install-hook  Enable repository-only tracking after installs/upgrades.' \
        'record     Append missing explicit native targets from stdin (hook action).' \
        '--aur      Also install the saved foreign selection using paru or yay.' \
        '--dry-run  Print commands only; do not validate availability or install.' \
        '' \
        'Update the target normally before installing. No repositories are added,' \
        'no packages are removed, and no system-wide upgrade is performed.'
}

die() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

require_command() {
    command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"
}

# Pacman returns 1 for an empty selection as well as for errors. Only accept
# the empty case if it produced neither package names nor an error message.
query_explicit() {
    local flag=$1 output=$2 status=0
    pacman "$flag" > "$output" 2> "$output.err" || status=$?
    if (( status != 0 )); then
        if (( status != 1 )) || [[ -s $output || -s $output.err ]]; then
            printf 'Pacman query %s failed:\n' "$flag" >&2
            while IFS= read -r line; do printf '%s\n' "$line" >&2; done < "$output.err"
            return "$status"
        fi
    fi
    LC_ALL=C sort -u -o "$output" "$output"
}

# Lock the stable directory inode, not a manifest that is atomically replaced.
lock_manifests() {
    require_command flock
    exec 9< "$PACKAGE_DIR"
    flock -x 9
}

export_packages() (
    require_command pacman
    require_command sort
    mkdir -p -- "$PACKAGE_DIR"
    lock_manifests
    local temp_dir
    temp_dir=$(mktemp -d "$PACKAGE_DIR/.pacman-export.XXXXXX")
    trap 'rm -rf -- "$temp_dir"' EXIT
    query_explicit -Qqen "$temp_dir/repo"
    query_explicit -Qqem "$temp_dir/foreign"
    # Finish both queries before replacing either saved selection.
    mv -- "$temp_dir/repo" "$REPO_FILE"
    mv -- "$temp_dir/foreign" "$FOREIGN_FILE"
    printf 'Exported explicit packages to:\n  %s\n  %s\n' "$REPO_FILE" "$FOREIGN_FILE"
)

# Set the named array. Permit blank lines and comments, but never shell code,
# options, repository prefixes, or whitespace inside a package name.
read_manifest() {
    local file=$1 line number=0
    local -n result=$2
    result=()
    [[ -r $file ]] || die "Cannot read $file; run export on the source machine first."
    while IFS= read -r line || [[ -n $line ]]; do
        number=$((number + 1))
        line=${line%$'\r'}
        [[ -z $line || $line == \#* ]] && continue
        [[ $line =~ ^[a-zA-Z0-9@_+][a-zA-Z0-9@._+-]*$ ]] ||
            die "Invalid package name in $file:$number: $line"
        result+=("$line")
    done < "$file"
}

# Only consider transaction targets, not every package already on the machine.
# Never prune entries, rewrite comments, or touch the foreign manifest.
record_packages() (
    (( EUID != 0 )) || die 'Run record as the manifest owner, not root.'
    local -a targets=() saved=() native=() added=()
    local -A explicit=() present=()
    local package temp_dir
    read_manifest /dev/stdin targets
    (( ${#targets[@]} > 0 )) || return 0
    require_command pacman
    require_command sort
    lock_manifests
    [[ ! -L $REPO_FILE ]] || die "Refusing to replace symlink: $REPO_FILE"
    read_manifest "$REPO_FILE" saved
    temp_dir=$(mktemp -d "$PACKAGE_DIR/.pacman-record.XXXXXX")
    trap 'rm -rf -- "$temp_dir"' EXIT
    query_explicit -Qqen "$temp_dir/native"
    read_manifest "$temp_dir/native" native
    for package in "${native[@]}"; do explicit["$package"]=1; done
    for package in "${saved[@]}"; do present["$package"]=1; done
    for package in "${targets[@]}"; do
        if [[ ${explicit[$package]+yes} && ! ${present[$package]+yes} ]]; then
            added+=("$package")
            present["$package"]=1
        fi
    done
    (( ${#added[@]} > 0 )) || return 0
    cp --preserve=mode -- "$REPO_FILE" "$temp_dir/merged"
    # Preserve existing text, including a final line without a newline.
    if [[ -s $REPO_FILE && -n $(tail -c 1 -- "$REPO_FILE") ]]; then
        printf '\n' >> "$temp_dir/merged"
    fi
    printf '%s\n' "${added[@]}" | LC_ALL=C sort -u >> "$temp_dir/merged"
    mv -- "$temp_dir/merged" "$REPO_FILE"
    printf 'Recorded %s explicit repository package(s) in %s\n' "${#added[@]}" "$REPO_FILE"
)

install_hook() (
    local dry_run=false user script hook temp_file value
    local -a hook_saved=()
    hook=/etc/pacman.d/hooks/95-dotfiles-pacman-explicit.hook
    if (( $# > 0 )); then
        [[ $# == 1 && $1 == --dry-run ]] || die 'Usage: install-hook [--dry-run]'
        dry_run=true
    fi
    (( EUID != 0 )) || die 'Run install-hook without sudo so it records your user and checkout.'
    user=$(id -un)
    script="$SCRIPT_DIR/pacman-packages.sh"
    # libalpm splits Exec arguments itself; reject characters requiring escaping.
    for value in "$user" "$script"; do
        case $value in
            *\"*|*\'*|*\\*|*$'\n'*|*$'\r'*)
                die 'Hook paths/usernames cannot contain quotes, backslashes, or newlines.' ;;
        esac
    done
    [[ -x /usr/bin/runuser ]] || die 'Required command not found: /usr/bin/runuser'
    read_manifest "$REPO_FILE" hook_saved
    temp_file=$(mktemp)
    trap 'rm -f -- "$temp_file"' EXIT
    printf '%s\n' \
        '[Trigger]' \
        'Operation = Install' \
        'Operation = Upgrade' \
        'Type = Package' \
        'Target = *' \
        '' \
        '[Action]' \
        'Description = Recording explicit repository packages in dotfiles...' \
        'When = PostTransaction' \
        "Exec = /usr/bin/runuser -u \"$user\" -- /usr/bin/bash \"$script\" record" \
        'NeedsTargets' > "$temp_file"
    if $dry_run; then
        printf 'Would install %s with contents:\n' "$hook"
        while IFS= read -r line; do printf '%s\n' "$line"; done < "$temp_file"
        return
    fi
    require_command flock
    require_command sudo
    if [[ -e $hook || -L $hook ]]; then
        if [[ ! -L $hook ]] && cmp -s -- "$temp_file" "$hook"; then
            printf 'Hook already installed: %s\n' "$hook"
            return
        fi
        die "An existing hook differs; leaving it untouched: $hook"
    fi
    sudo install -Dm644 -- "$temp_file" "$hook"
    printf 'Installed %s for user %s. Keep this checkout at %s.\n' "$hook" "$user" "$SCRIPT_DIR/.."
)

print_command() {
    printf '  '
    printf '%q ' "$@"
    printf '\n'
}

install_packages() {
    local include_aur=false dry_run=false helper='' preflight_output
    local -a repo=() foreign=() privilege=()
    while (( $# )); do
        case $1 in
            --aur) include_aur=true ;;
            --dry-run) dry_run=true ;;
            *) die "Unknown install option: $1 (see --help)" ;;
        esac
        shift
    done

    read_manifest "$REPO_FILE" repo
    if $include_aur; then
        read_manifest "$FOREIGN_FILE" foreign
    fi
    if (( ${#repo[@]} == 0 && ${#foreign[@]} == 0 )); then
        printf 'No packages selected; nothing to install.\n'
        return
    fi

    if (( EUID != 0 && ${#repo[@]} > 0 )); then
        privilege=(sudo)
    fi
    if (( ${#foreign[@]} > 0 )); then
        if command -v paru >/dev/null 2>&1; then
            helper=paru
        elif command -v yay >/dev/null 2>&1; then
            helper=yay
        elif $dry_run; then
            helper=paru
            printf 'Preview assumes paru; install paru or yay before using --aur.\n'
        else
            die '--aur requires an existing paru or yay; no helper will be bootstrapped.'
        fi
    fi

    printf 'Selection: %s repository packages, %s foreign packages.\n' "${#repo[@]}" "${#foreign[@]}"
    if $dry_run; then
        printf 'Preview only; availability and permissions have not been checked:\n'
        if (( ${#repo[@]} > 0 )); then
            print_command "${privilege[@]}" pacman -S --needed -- "${repo[@]}"
        fi
        if (( ${#foreign[@]} > 0 )); then
            print_command "$helper" -S --needed -- "${foreign[@]}"
            printf 'Run AUR installation as a normal user, not root.\n'
        fi
        return
    fi

    require_command pacman
    if (( ${#foreign[@]} > 0 && EUID == 0 )); then
        die 'AUR builds must run as a normal user. Re-run without sudo; pacman will use sudo as needed.'
    fi
    if (( ${#privilege[@]} > 0 )); then
        require_command sudo
    fi
    if (( ${#repo[@]} > 0 )); then
        printf 'Checking repository package availability against local sync databases...\n'
        if ! preflight_output=$(pacman -Sp --print-format '%n' -- "${repo[@]}" 2>&1); then
            printf '%s\n' "$preflight_output" >&2
            die 'Repository preflight failed. Check the errors above, enabled CachyOS/multilib repositories, and target system updates. No packages were installed.'
        fi
    fi

    printf 'The target should already be fully updated. Confirmation prompts remain enabled.\n'
    if (( ${#repo[@]} > 0 )); then
        "${privilege[@]}" pacman -S --needed -- "${repo[@]}"
    fi
    if (( ${#foreign[@]} > 0 )); then
        printf 'Foreign packages may be AUR or local-only; review build files before approving.\n'
        if ! "$helper" -S --needed -- "${foreign[@]}"; then
            die 'Foreign installation failed. Packages unavailable from AUR require their original package files/build sources. Earlier installs are not rolled back; fix the reported issue and re-run.'
        fi
    fi
}

case ${1:-} in
    export)
        (( $# == 1 )) || die 'export takes no options (see --help).'
        export_packages
        ;;
    install)
        shift
        install_packages "$@"
        ;;
    install-hook)
        shift
        install_hook "$@"
        ;;
    record)
        (( $# == 1 )) || die 'record takes package names on stdin, not arguments.'
        record_packages
        ;;
    -h|--help)
        usage
        ;;
    '')
        usage >&2
        exit 1
        ;;
    *) die "Unknown command: $1 (see --help)" ;;
esac
