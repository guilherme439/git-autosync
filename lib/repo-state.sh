# The checks the committer and the puller share: both refuse to touch a
# checkout in a state they do not expect.

# Why a command run under `timeout` failed, for the line that reports it. git's
# own complaint is already in the journal above it, since stderr goes there.
failure_reason() {  # <exit code>
    if [ "$1" -eq 124 ]; then
        echo "timed out"
    else
        echo "exit $1"
    fi
}

# Prints what is wrong with the checkout, or nothing when it is fine to sync:
# an operation left half-done, conflicts, or HEAD off the synced branch.
check_repo_state_problem() {  # <branch>
    local op branch
    for op in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
        if [ -e "$(git rev-parse --git-path "$op")" ]; then
            echo "an unfinished git operation was left behind ($op)"
            return
        fi
    done
    if [ -n "$(git ls-files --unmerged)" ]; then
        echo "there are unresolved conflicts"
        return
    fi
    branch="$(git symbolic-ref --short -q HEAD)"
    if [ "$branch" != "$1" ]; then
        echo "HEAD is on '${branch:-a detached commit}', not $1"
    fi
}
