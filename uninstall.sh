#!/bin/bash
#
# Stops syncing every repo and removes what install.sh installed, along with
# git-autosync's state. The repos and their settings files stay.
#
set -uo pipefail

UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/git-autosync"

for unit in $(systemctl --user list-units --all --plain --no-legend 'git-autosync-*@*' | cut -d' ' -f1); do
    systemctl --user disable --now "$unit" 2>/dev/null
    echo "Stopped $unit"
done

# Instances enabled but not loaded right now leave their links behind.
rm -f "$UNIT_DIR"/*.wants/git-autosync-*@*
rm -rf "$UNIT_DIR"/git-autosync-pull@*.timer.d
rm -f "$UNIT_DIR"/git-autosync-pull@.service "$UNIT_DIR"/git-autosync-pull@.timer "$UNIT_DIR"/git-autosync-watch@.service
rm -f "$HOME/.local/bin/git-autosync"
rm -rf "$STATE_DIR"
systemctl --user daemon-reload
echo "Uninstalled git-autosync"
