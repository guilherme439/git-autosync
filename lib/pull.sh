#!/bin/bash
#
# Pulls what other machines pushed: git-autosync-pull@.timer runs it every few
# minutes, in both modes.
#
#     pull.sh <repo>
#
# Only ever fast-forwards. It stays quiet when there is nothing to pull or no
# network, since the next run is the retry. In sync mode, local edits and
# unpushed commits are the committer's, which rebases them on its next run.
#
source "$(dirname "$(readlink -f "$0")")/common.sh" "$1"
cd "$REPO" || exit 1
load_settings_or_report || exit 1

if ! take_operation_lock 0; then
    log "another git operation in progress, trying again next time"
    exit 0
fi
install_unit_files
follow_settings_changes

LS_REMOTE="$(timeout 30 git ls-remote "$REMOTE" "refs/heads/$BRANCH")"
CODE=$?
if [ $CODE -ne 0 ]; then
    log "WARN: remote unreachable ($(failure_reason $CODE)), trying again next time"
    exit 0
fi
REMOTE_TIP="$(cut -f1 <<<"$LS_REMOTE")"
if [ -z "$REMOTE_TIP" ]; then
    log "WARN: the remote has no $BRANCH branch, trying again next time"
    exit 0
fi
# Fails for a commit not fetched yet, which is exactly the one to pull.
if git merge-base --is-ancestor "$REMOTE_TIP" HEAD 2>/dev/null; then
    resolve_problems pull-blocked
    exit 0
fi

PROBLEM="$(check_repo_state_problem "$BRANCH")"
if [ -n "$PROBLEM" ]; then
    report_error repo-state "Not syncing: $PROBLEM - see git-autosync status"
    exit 0
fi
resolve_problems repo-state

if [[ $MODE == sync && -n "$(git status --porcelain)" ]]; then
    log "local changes waiting to be committed, leaving the pull to the committer"
    exit 0
fi

# In pull mode, git applies the pull over local edits that don't touch the
# incoming files, and refuses otherwise.
# Fetched, then merged from the upstream ref, never with git pull, for the
# reason commit-push.sh gives.
BEFORE="$(git rev-parse HEAD)"
timeout 60 git fetch --no-write-fetch-head "$REMOTE" "$BRANCH" &&
    timeout 60 git merge --ff-only "$REMOTE/$BRANCH"
CODE=$?
if [ $CODE -eq 124 ]; then
    log "WARN: pull timed out, trying again next time"
    exit 0
fi
if [ $CODE -ne 0 ]; then
    if [[ $MODE == sync ]]; then
        log "WARN: fetch and fast-forward failed (exit $CODE), usually local commits waiting for the committer"
    else
        report_warning pull-blocked "Can't pull: local edits or commits are in the way - see git-autosync status"
    fi
    exit 0
fi
resolve_problems pull-blocked
AFTER="$(git rev-parse HEAD)"
report_success "Pulled $(git rev-list --count "$BEFORE..$AFTER") commit(s)"

# As they are after the pull, which may have changed them or the hook itself.
load_settings_or_report || exit 1
follow_settings_changes
run_hook after-pull "$AFTER_PULL_HOOK" "$BEFORE" "$AFTER"
