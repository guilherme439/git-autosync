# Desktop notifications, titled with the repo's name.
#
# A problem is keyed by what failed. Each notification it sends repeats only
# once REPEAT_ERROR_SECONDS have passed while the exact same one keeps coming
# up; a different message notifies straight away. Resolving the problem, once
# the step it is about succeeds, lets all of them notify again.

PROBLEMS_DIR="$STATE_DIR/problems"

send_notification() {  # <urgency> <icon> <title> <message>
    notify-send -u "$1" -i "$2" "$3: $REPO_NAME" "$4" 2>/dev/null || true
}

report_success() {  # <message>
    log "$1"
    send_notification normal emblem-default "Git Autosync" "$1"
}

report_error() {  # <problem> <message>
    log "ERROR: $2"
    report_problem "$1" critical dialog-error "$2"
}

report_warning() {  # <problem> <message>
    log "WARN: $2"
    report_problem "$1" normal dialog-warning "$2"
}

# Each message the problem sent is a file under its folder, named after the
# message's hash and modified when it last notified.
report_problem() {  # <problem> <urgency> <icon> <message>
    local marker
    marker="$PROBLEMS_DIR/$1/$(printf '%s' "$4" | sha1sum | cut -c1-12)"
    if notified_recently "$marker"; then
        log "(notified recently, quiet until $(date -d "@$(( $(stat -c %Y "$marker") + REPEAT_ERROR_SECONDS ))" '+%F %R'))"
        return
    fi
    mkdir -p "${marker%/*}"
    printf '%s\n' "$4" > "$marker"
    send_notification "$2" "$3" "Git Autosync Error" "$4"
}

notified_recently() {  # <marker>
    [[ -f "$1" ]] && (( $(date +%s) - $(stat -c %Y "$1") < REPEAT_ERROR_SECONDS ))
}

resolve_problems() {  # <problem>...
    local problem
    for problem in "$@"; do
        rm -rf "${PROBLEMS_DIR:?}/$problem"
    done
}
