# The systemd unit files, rendered from systemd/ for this checkout of
# git-autosync. Sourced by install.sh, and by every pull run, which keeps them
# in step with the checkout: an update of git-autosync reaches systemd on the
# next pull of any repo.

GIT_AUTOSYNC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

rendered_unit() {  # <template>
    sed "s|{{BIN}}|$GIT_AUTOSYNC_ROOT/bin/git-autosync|g" "$1"
}

# Writes each unit file that differs from this checkout's. Prints whether any
# did, and reloads systemd when so.
install_unit_files() {
    local template target changed=0
    mkdir -p "$UNIT_DIR"
    for template in "$GIT_AUTOSYNC_ROOT"/systemd/*; do
        target="$UNIT_DIR/$(basename "$template")"
        if [[ "$(rendered_unit "$template")" != "$(cat "$target" 2>/dev/null)" ]]; then
            rendered_unit "$template" > "$target"
            changed=1
        fi
    done
    if (( changed )); then
        systemctl --user daemon-reload
        echo "installed the updated unit files"
    fi
}
