# Sourced by every script that works on one repo, with the repo's path as its
# argument. Sets where that repo's files live and how to load its settings.

LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Filled in only when the session did not pass them to systemd already.
: "${DBUS_SESSION_BUS_ADDRESS:=unix:path=/run/user/$(id -u)/bus}"
export DBUS_SESSION_BUS_ADDRESS

if ! REPO="$(git -C "$1" rev-parse --show-toplevel 2>/dev/null)"; then
    echo "ERROR: $1 is not a git repository" >&2
    exit 1
fi
REPO_NAME="$(basename "$REPO")"
INSTANCE="$(systemd-escape --path "$REPO")"

PULL_TIMER="git-autosync-pull@$INSTANCE.timer"
PULL_SERVICE="git-autosync-pull@$INSTANCE.service"
WATCH_SERVICE="git-autosync-watch@$INSTANCE.service"

# Locks and debounce marks: gone at logout, like the units using them.
RUN_DIR="${XDG_RUNTIME_DIR:-/tmp/git-autosync-$(id -u)}/git-autosync/$INSTANCE"
# Open problems and the enabled settings' hash: kept across reboots.
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/git-autosync/$INSTANCE"
mkdir -p "$RUN_DIR"

log() { echo "$*"; }

# Until load_settings replaces it, so a problem loading them still notifies.
REPEAT_ERROR_SECONDS=86400

# Sets MODE, BRANCH, REMOTE, PULL_INTERVAL_SECONDS, DEBOUNCE_SECONDS,
# WATCH_EXCLUDE, AFTER_PULL_HOOK, AFTER_COMMIT_HOOK, REPEAT_ERROR_SECONDS,
# CONNECTION_ATTEMPTS and CONNECTION_RETRY_DELAY_SECONDS.
# When the settings are missing or wrong, sets SETTINGS_ERROR to why, and fails.
load_settings() {
    local output
    if ! output="$(python3 "$LIB/settings.py" "$REPO" 2>&1)"; then
        SETTINGS_ERROR="$output"
        return 1
    fi
    eval "$output"
}

# The services' way: a problem notifies.
load_settings_or_report() {
    if ! load_settings; then
        report_error settings "Can't read the settings: $SETTINGS_ERROR"
        return 1
    fi
    resolve_problems settings
}

# One git operation at a time per repo: the pull run, the committer, and
# enabling or disabling, which restart the watcher. Held on descriptor 9 until
# the process ends, killed or not.
take_operation_lock() {  # <seconds to wait>
    exec 9>"$RUN_DIR/operation.lock"
    flock -w "$1" 9
}

source "$LIB/notify.sh"
source "$LIB/repo-state.sh"
source "$LIB/unit-files.sh"
source "$LIB/units.sh"
source "$LIB/hooks.sh"
