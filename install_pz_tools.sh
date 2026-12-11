#!/usr/bin/env bash
# Install a consistent, shared set of PZ management tools. Does not touch game data.
set -euo pipefail
umask 022

REPO='Capt-Blackcat/pz_dedic_DMT'
ROOT='/opt/pz-tools'
BIN='/usr/local/bin'
REF=main
SOURCE=''
usage() {
    printf '%s\n' 'Usage: sudo bash install_pz_tools.sh [--ref REF | --source DIRECTORY]' \
        '  --ref REF          GitHub branch, tag or commit (default: main)' \
        '  --source DIRECTORY Install from a trusted local checkout instead of GitHub'
}
while (($#)); do
    case "$1" in
        --ref) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; REF=$2; shift 2 ;;
        --source) [[ $# -ge 2 ]] || { usage >&2; exit 2; }; SOURCE=$2; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
(( EUID == 0 )) || { echo '[ERROR] Run with sudo.' >&2; exit 1; }
for command in python3 flock install mktemp; do
    command -v "$command" >/dev/null || { echo "[ERROR] Missing dependency: $command" >&2; exit 1; }
done

# Keep executable code outside the operator-writable game tree.
install -d -o root -g root -m 0755 "$ROOT" "$ROOT/releases" "$BIN"
exec 9>"$ROOT/.install.lock"
flock -x 9
stage=$(mktemp -d "$ROOT/releases/.stage-XXXXXXXX")
links=$(mktemp -d "$ROOT/.links-XXXXXXXX")
cleanup() {
    if [[ -n "$stage" && -d "$stage" ]]; then rm -rf -- "$stage"; fi
    rm -rf -- "$links"
}
trap cleanup EXIT

files=(pz_import.py pz_export.py pz_start.py pz_validation.py pz_permissions.py install_pz_tools.sh)
if [[ -n "$SOURCE" ]]; then
    for file in "${files[@]}"; do
        install -o root -g root -m 0644 "$SOURCE/$file" "$stage/$file"
    done
    revision=local
else
    command -v curl >/dev/null || { echo '[ERROR] curl is required.' >&2; exit 1; }
    # Resolve the ref once so all files come from the same commit, even during a push.
    if [[ "$REF" =~ ^[0-9a-fA-F]{40}$ ]]; then
        revision=$REF
    else
        encoded=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$REF")
        revision=$(curl -fsSL --retry 3 --connect-timeout 15 \
            "https://api.github.com/repos/$REPO/commits/$encoded" |
            python3 -c 'import json, sys; print(json.load(sys.stdin)["sha"])')
    fi
    [[ "$revision" =~ ^[0-9a-fA-F]{40}$ ]] || { echo '[ERROR] Invalid commit SHA.' >&2; exit 1; }
    for file in "${files[@]}"; do
        curl -fsSL --retry 3 --connect-timeout 15 \
            "https://raw.githubusercontent.com/$REPO/$revision/$file" -o "$stage/$file"
        chmod 0644 "$stage/$file"
    done
fi

# Validate before publishing. An interrupted/failed download leaves the old release active.
python3 -m py_compile "$stage"/pz_*.py
bash -n "$stage/install_pz_tools.sh"
for file in pz_import.py pz_export.py pz_start.py pz_permissions.py; do
    /usr/bin/python3 -E -s "$stage/$file" --help >/dev/null
done
rm -rf -- "$stage/__pycache__"
printf '%s\n' "$revision" > "$stage/REVISION"
chmod 0755 "$stage"
release="$ROOT/releases/$(date -u +%Y%m%dT%H%M%SZ)-$(basename "$stage" | cut -c8-)"
mv -- "$stage" "$release"
stage=''

# Wrappers use an absolute release path for one invocation, including Python imports.
# Do not search the user's home or PYTHONPATH for privileged code.
for entry in start import export permissions; do
    cat > "$links/pz-$entry" <<EOF
#!/bin/sh
set -eu
release=\$(readlink -f /opt/pz-tools/current)
exec /usr/bin/python3 -E -s "\$release/pz_$entry.py" "\$@"
EOF
    install -o root -g root -m 0755 "$links/pz-$entry" "$BIN/pz-$entry"
done
cat > "$links/pz-tools-update" <<'EOF'
#!/bin/sh
set -eu
release=$(readlink -f /opt/pz-tools/current)
exec /bin/bash "$release/install_pz_tools.sh" "$@"
EOF
install -o root -g root -m 0755 "$links/pz-tools-update" "$BIN/pz-tools-update"
ln -s "$release" "$links/current"
mv -Tf -- "$links/current" "$ROOT/current"
printf '[OK] PZ tools installed: %s\n' "$revision"
printf '[OK] Commands: pz-start, pz-import, pz-export, pz-permissions, pz-tools-update\n'
