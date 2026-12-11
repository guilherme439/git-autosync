# What `git-autosync status` prints about one repo. Sourced after common.sh.

if [[ -t 1 ]]; then
    BOLD='\033[1m'
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[1;33m'
    RESET='\033[0m'
else
    BOLD='' RED='' GREEN='' YELLOW='' RESET=''
fi

field() {  # <label> <value>
    printf '  %-10s %b\n' "$1" "$2"
}

unit_state() {  # <unit>
    if systemctl --user is-active --quiet "$1"; then
        echo "${GREEN}running${RESET}"
    else
        echo "${RED}$(systemctl --user is-active "$1")${RESET}"
    fi
}

# Seconds in the largest unit that divides them: 300 is "5m".
duration_text() {  # <seconds>
    local unit
    for unit in d:86400 h:3600 m:60; do
        if (( $1 % ${unit#*:} == 0 )); then
            echo "$(( $1 / ${unit#*:} ))${unit%%:*}"
            return
        fi
    done
    echo "${1}s"
}

pull_timer_state() {
    if systemctl --user is-active --quiet "$PULL_TIMER"; then
        local next
        # The next run's day, date and time, or "-" while a run is going.
        next="$(systemctl --user list-timers "$PULL_TIMER" --no-legend --no-pager |
            awk 'NR == 1 { print ($1 == "-" || $1 == "n/a") ? "now" : "at " $3 }')"
        echo "${GREEN}on${RESET}, every $(duration_text "$PULL_INTERVAL_SECONDS"), next $next"
    else
        echo "${RED}stopped${RESET}"
    fi
}

# Every message an open problem sent, under the problem's name.
print_problems() {
    local problem marker label=problems
    for problem in "$PROBLEMS_DIR"/*/; do
        for marker in "$problem"*; do
            [[ -f "$marker" ]] || continue
            field "$label" "${YELLOW}$(basename "$problem")${RESET}: $(cat "$marker") (notified $(date -r "$marker" '+%F %R'))"
            label=""
        done
    done
    [[ -n "$label" ]] && field problems "${GREEN}none${RESET}"
}

print_status() {
    echo -e "${BOLD}$REPO_NAME${RESET}  ${REPO/#$HOME/\~}"
    if ! load_settings; then
        field settings "${RED}$SETTINGS_ERROR${RESET}"
        return
    fi
    field mode "$MODE"
    field pulling "$(pull_timer_state)"
    if [[ $MODE == sync ]]; then
        field watching "$(unit_state "$WATCH_SERVICE")"
    fi
    print_problems
}

print_recent_log() {
    echo
    echo "Recent activity:"
    # Its own lines only, without systemd's starts and stops.
    journalctl --user -q --no-pager -n 10 -u "$PULL_SERVICE" -u "$WATCH_SERVICE" \
        -t git-autosync-pull -t git-autosync-watch | sed 's/^/  /'
}
