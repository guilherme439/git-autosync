# A repo's systemd instances: its pull timer runs in both modes, its watcher
# only in sync mode. Needs load_settings first.

SETTINGS_HASH="$STATE_DIR/settings.sha"
INTERVAL_DROP_IN="$UNIT_DIR/$PULL_TIMER.d/interval.conf"

units_installed() {
    systemctl --user cat "git-autosync-pull@.timer" >/dev/null 2>&1
}

is_enabled() {
    [[ -f "$SETTINGS_HASH" ]]
}

settings_hash() {
    sha1sum "$REPO/.git-autosync.toml" | cut -d' ' -f1
}

write_pull_interval() {
    mkdir -p "$(dirname "$INTERVAL_DROP_IN")"
    printf '[Timer]\nOnUnitActiveSec=%ss\n' "$PULL_INTERVAL_SECONDS" > "$INTERVAL_DROP_IN"
    systemctl --user daemon-reload
}

# Restarting the watcher kills any commit it is in the middle of, so callers
# hold the operation lock.
enable_units() {
    write_pull_interval || return 1
    systemctl --user -q enable "$PULL_TIMER" || return 1
    systemctl --user restart "$PULL_TIMER" || return 1
    if [[ $MODE == sync ]]; then
        systemctl --user -q enable "$WATCH_SERVICE" || return 1
        systemctl --user restart "$WATCH_SERVICE" || return 1
    else
        systemctl --user -q disable --now "$WATCH_SERVICE" 2>/dev/null
    fi
    mkdir -p "$STATE_DIR"
    settings_hash > "$SETTINGS_HASH"
}

disable_units() {
    systemctl --user -q disable --now "$PULL_TIMER" "$WATCH_SERVICE" 2>/dev/null
    rm -rf "$STATE_DIR" "$(dirname "$INTERVAL_DROP_IN")"
    systemctl --user daemon-reload
}

# A mode, interval or debounce changed by a commit, made here or pulled,
# applies on the next pull run.
follow_settings_changes() {
    is_enabled || return 0
    [[ "$(settings_hash)" == "$(cat "$SETTINGS_HASH")" ]] && return 0
    log "the settings changed, applying them"
    enable_units
}
