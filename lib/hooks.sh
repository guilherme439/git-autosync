# Runs a hook from the settings as a shell command in the repo root, with the
# commits before and after what it is about in GIT_AUTOSYNC_BEFORE and
# GIT_AUTOSYNC_AFTER. A hook writing files runs after the push, so the commit it
# follows is never still local when the watcher sees them.
run_hook() {  # <name> <command> <before> <after>
    [[ -n "$2" ]] || return 0
    log "running the $1 hook: $2"
    # Without the lock's descriptor, so nothing the hook leaves running holds it.
    if (cd "$REPO" && GIT_AUTOSYNC_BEFORE="$3" GIT_AUTOSYNC_AFTER="$4" bash -c "$2") 9>&-; then
        resolve_problems "hook-$1"
    else
        report_error "hook-$1" "The $1 hook failed (exit $?) - see git-autosync status"
    fi
}
