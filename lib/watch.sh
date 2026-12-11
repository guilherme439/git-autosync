#!/bin/bash
#
# Watches the repo and runs the committer on every change, in sync mode:
# git-autosync-watch@.service keeps it running.
#
#     watch.sh <repo>
#
# What git ignores never starts a commit run: changes to it are dropped as git
# itself reads .gitignore, and the folders it ignores when the watcher starts
# are not watched at all.
#
source "$(dirname "$(readlink -f "$0")")/common.sh" "$1"
cd "$REPO" || exit 1
load_settings_or_report || exit 1

escape_regex() {  # <text>
    sed 's/[][\.^$*+?(){}|]/\\&/g' <<<"$1"
}

# The --exclude regex: WATCH_EXCLUDE's names, and the folders git ignores now.
exclude_regex() {
    local folders
    folders="$(git ls-files --others --ignored --exclude-standard --directory |
        sed -n 's|/$||p' | while read -r folder; do escape_regex "$folder"; done | paste -sd'|')"
    if [[ -z "$folders" ]]; then
        echo "$WATCH_EXCLUDE"
    else
        echo "$WATCH_EXCLUDE|^$(escape_regex "$REPO")/($folders)(/|\$)"
    fi
}

is_ignored() {  # <path>
    git check-ignore -q -- "$1"
}

log "watching $REPO"

# Edits made before this start, a reboot or a settings change, would otherwise
# wait for the next edit.
"$LIB/commit-push.sh" "$REPO"

inotifywait -m -r -q -e modify,create,delete,move --exclude "$(exclude_regex)" "$REPO" |
while read -r directory event filename; do
    if is_ignored "$directory$filename"; then
        continue
    fi
    log "change: $event ${directory#"$REPO"/}$filename"
    "$LIB/commit-push.sh" "$REPO"
done
