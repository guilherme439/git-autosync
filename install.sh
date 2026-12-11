#!/bin/bash
#
# Installs git-autosync for this user: the CLI into ~/.local/bin and the
# systemd units into ~/.config/systemd/user, then syncs this clone in pull
# mode, so it keeps itself up to date. Safe to run again.
#
set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
BIN="$ROOT/bin/git-autosync"
BIN_DIR="$HOME/.local/bin"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

for tool in git inotifywait flock timeout systemctl systemd-escape python3; do
    command -v "$tool" >/dev/null || fail "$tool is not installed"
done
python3 -c 'import tomllib' 2>/dev/null || fail "python3 is older than 3.11, which git-autosync needs for tomllib"
command -v notify-send >/dev/null || echo "WARN: notify-send is not installed, so there will be no desktop notifications"
systemctl --user show-environment >/dev/null 2>&1 || fail "can't reach the systemd user bus (not in a login session?)"

source "$ROOT/lib/unit-files.sh"
install_unit_files
mkdir -p "$BIN_DIR"
ln -sfn "$BIN" "$BIN_DIR/git-autosync"
echo "Installed git-autosync: units in ${UNIT_DIR/#$HOME/\~}, CLI in ${BIN_DIR/#$HOME/\~}"

OWN_TIMER="git-autosync-pull@$(systemd-escape --path "$ROOT").timer"
if systemctl --user is-enabled --quiet "$OWN_TIMER"; then
    exit 0
fi
if git -C "$ROOT" remote get-url origin >/dev/null 2>&1; then
    "$BIN" enable "$ROOT"
else
    echo "WARN: this clone has no origin remote yet. Once it has one, run: git-autosync enable $ROOT"
fi
