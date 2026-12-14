#!/bin/bash
#
# Commits and pushes the repo's changes once they settle, in sync mode: the
# watcher runs it on every change, and each run restarts the wait.
#
#     commit-push.sh <repo>
#
SELF="$(readlink -f "$0")"
source "$(dirname "$SELF")/common.sh" "$1"
cd "$REPO" || exit 1
load_settings_or_report || exit 1

# The pid of the run still waiting out its debounce, and the mark that a change
# is pending for it.
TIMER_FILE="$RUN_DIR/debounce.pid"
PENDING_MARK="$RUN_DIR/change-pending"

UPSTREAM="$REMOTE/$BRANCH"

remote_reachable() {
    local attempt output code
    for ((attempt = 1; attempt <= CONNECTION_ATTEMPTS; attempt++)); do
        output="$(timeout 30 git ls-remote --exit-code "$REMOTE" 2>&1)"
        code=$?
        if [ $code -eq 0 ]; then
            return 0
        fi
        log "$output"
        report_warning remote-unreachable "Git connection: attempt $attempt failed ($(failure_reason $code))"
        if (( attempt < CONNECTION_ATTEMPTS )); then
            sleep "$CONNECTION_RETRY_DELAY_SECONDS"
        fi
    done
    report_warning remote-unreachable "No connection to the remote after $CONNECTION_ATTEMPTS attempts, nothing was pushed. The next change tries again"
    return 1
}

commit_and_push() {
    log "Debounce timer expired, checking for changes..."

    local problem
    problem="$(check_repo_state_problem "$BRANCH")"
    if [ -n "$problem" ]; then
        report_error repo-state "Not syncing: $problem - see git-autosync status"
        return
    fi
    resolve_problems repo-state

    # .gitignore decides what belongs here. A failure here would otherwise read
    # as there being nothing to commit.
    if ! git add -A "$REPO"; then
        report_error add-failed "git add failed - see git-autosync status"
        return
    fi
    resolve_problems add-failed

    # Taken now: once the commit lands, the staged set is empty. A run with
    # nothing new still pushes what an earlier run committed but never pushed.
    local staged unpushed
    staged="$(git diff --cached --name-only)"
    unpushed="$(git rev-list --count "$UPSTREAM..HEAD" 2>/dev/null)"
    if [ -z "$staged" ] && [ "${unpushed:-0}" -eq 0 ]; then
        log "Nothing to commit or push"
        return
    fi

    if ! remote_reachable; then
        git reset -q HEAD
        return
    fi
    resolve_problems remote-unreachable

    # The newest remote commit this checkout already has. The upstream ref can
    # be past it, moved by any fetch without anything being merged.
    local remote_before code pushed
    remote_before="$(git merge-base HEAD "$UPSTREAM" 2>/dev/null)"
    if [ -n "$staged" ]; then
        git commit -q -m "Auto-commit: $(date '+%Y-%m-%d %H:%M:%S')"
        code=$?
        if [ $code -ne 0 ]; then
            report_error commit-failed "git commit failed (exit $code) - see git-autosync status"
            return
        fi
        resolve_problems commit-failed
        pushed="$(printf '%s\n' "$staged" | wc -l) file(s)"
    else
        log "Nothing new to commit, but $unpushed commit(s) never reached the remote"
        pushed="$unpushed commit(s) left behind by an earlier run"
    fi

    # Fetched, then rebased onto the upstream ref, never with git pull: a pull
    # reads what it fetched back from .git/FETCH_HEAD, which any fetch running
    # at the same time (an editor's autofetch) also writes, and it then refuses
    # with "Cannot rebase onto multiple branches".
    timeout 30 git fetch --no-write-fetch-head "$REMOTE" "$BRANCH" &&
        timeout 30 git rebase "$UPSTREAM"
    code=$?
    if [ $code -ne 0 ]; then
        log "ERROR: fetch and rebase failed ($(failure_reason $code))"
        # Only when the rebase actually started. If aborting fails, the next
        # run's state check refuses to sync until it is resolved.
        if [ -d "$(git rev-parse --git-path rebase-merge)" ] && ! git rebase --abort; then
            log "ERROR: rebase --abort failed"
        fi
        report_error integrate-failed "Could not integrate the remote changes - see git-autosync status"
        return
    fi
    resolve_problems integrate-failed

    local upstream_tip pulled
    upstream_tip="$(git rev-parse "$UPSTREAM")"
    pulled="$(git rev-list --count "$remote_before..$upstream_tip" 2>/dev/null)"
    if (( ${pulled:-0} > 0 )); then
        report_success "Pulled $pulled commit(s)"
    fi

    timeout 30 git push -q "$REMOTE" "$BRANCH"
    code=$?
    if [ $code -eq 0 ]; then
        resolve_problems push-failed
        report_success "Pushed $pushed"
    else
        report_error push-failed "Push failed ($(failure_reason $code)) - see git-autosync status"
    fi

    # After the push, whatever came of it: what a hook writes starts the next
    # run, which must not find this commit still local. As the settings are
    # after the rebase, which may have changed them.
    load_settings_or_report || return
    if (( ${pulled:-0} > 0 )); then
        run_hook after-pull "$AFTER_PULL_HOOK" "$remote_before" "$upstream_tip"
    fi
    run_hook after-commit "$AFTER_COMMIT_HOOK" "$upstream_tip" "$(git rev-parse HEAD)"
}

# Kill the run still waiting out its debounce, if any.
if [ -f "$TIMER_FILE" ]; then
    OLD_PID=$(cat "$TIMER_FILE")
    # Only a run of this script: the file outlives a run killed mid-wait, and
    # its pid can since belong to anything.
    if ps -o args= -p "$OLD_PID" 2>/dev/null | grep -q "commit-push.sh"; then
        # A run past its wait takes itself out of the timer file, so this only
        # finds one still waiting, with nothing but sleep under it, bar the
        # instant in between.
        if [ "$(ps -o comm= --ppid "$OLD_PID")" != "sleep" ]; then
            log "WARN: killing run $OLD_PID partway through, a commit it made may be left unpushed"
        fi
        kill "$OLD_PID" 2>/dev/null
    fi
fi

(
    sleep "$DEBOUNCE_SECONDS"

    # Past the wait, this run is working rather than waiting. It leaves the
    # timer file, so a change arriving now starts a run of its own instead of
    # killing this one halfway, and it takes the pending mark, which such a
    # change sets again for that run. A mark already gone was taken by a run
    # that woke as this one started, and that run's `git add` has this change.
    [ "$(cat "$TIMER_FILE" 2>/dev/null)" = "$BASHPID" ] && rm -f "$TIMER_FILE"
    [ -f "$PENDING_MARK" ] || exit
    rm -f "$PENDING_MARK"

    # Waits rather than skipping, since the pull timer takes the lock too. When
    # the wait runs out it starts over, since the mark was taken above and the
    # change would otherwise sit until the next one.
    if ! take_operation_lock 120; then
        log "WARN: another git operation still running after 120s, trying again in ${DEBOUNCE_SECONDS}s"
        "$SELF" "$REPO"
        exit
    fi

    commit_and_push
) &

echo $! > "$TIMER_FILE"
touch "$PENDING_MARK"
