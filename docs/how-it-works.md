# How it works

## Units

Each synced repo is an instance of three template units, named after its
escaped path (`systemd-escape --path`):

| Unit | Runs | In |
|---|---|---|
| `git-autosync-pull@<repo>.timer` | the pull service, 30s after it starts and every `pull-interval` after | both modes |
| `git-autosync-pull@<repo>.service` | `git-autosync pull <repo>` | both modes |
| `git-autosync-watch@<repo>.service` | `git-autosync watch <repo>`, kept running | sync mode |

`enable` turns on the ones the repo's mode needs, and writes the repo's
`pull-interval` into a drop-in for its timer
(`~/.config/systemd/user/git-autosync-pull@<repo>.timer.d/interval.conf`).
Every pull run compares the settings file with the one `enable` last applied,
and re-applies it when it changed. A mode or interval changed here or pulled
takes effect on the next pull run.

Every pull run, of any repo, also rewrites the unit files that differ from
git-autosync's checkout, so an update of git-autosync reaches systemd within
one pull interval. A running watcher keeps its loop's old code until it
restarts, at the next login; the committer it starts runs the new code.

## The pull run (`lib/pull.sh`)

1. Asks the remote for the branch's tip (`git ls-remote`). When the remote is
   unreachable or the tip is already here, it stops quietly: the next run is
   the retry.
2. Refuses a checkout in the middle of a rebase or merge, with conflicts, or
   off the synced branch.
3. In sync mode, it leaves the pull to the committer when there are local
   edits.
4. Pulls, fast-forward only. In pull mode, git applies it over local edits
   that don't touch the incoming files, and refuses otherwise.
5. Re-reads the settings, as the pull may have changed them, and runs the
   `after-pull` hook.

## The committer (`lib/watch.sh`, `lib/commit-push.sh`)

The watcher runs the committer once when it starts, for edits made before,
and again on every change inotify reports, except for:

- the `unwatched` names, which inotify never watches;
- the folders git ignores when the watcher starts, which it never watches
  either (`git ls-files --others --ignored --directory`);
- any other path git ignores, checked per change with `git check-ignore`, so
  `.gitignore` applies exactly as git reads it.

Each committer run first kills the one still waiting, then waits out the
debounce. A run past its wait leaves the timer file, so a change arriving
while it works starts a run of its own instead of killing it halfway.

After the wait, it commits everything `.gitignore` doesn't exclude, rebases
onto the remote (`git fetch`, then `git rebase`), and pushes. A run with nothing
new to commit still pushes commits an earlier run left unpushed. Then come the
hooks:

| Hook | When | `GIT_AUTOSYNC_BEFORE`, `GIT_AUTOSYNC_AFTER` |
|---|---|---|
| `after-pull` | the rebase brought in remote commits | the last remote commit this checkout had, the new remote tip |
| `after-commit` | always, after the push | the remote tip, this checkout's new HEAD |

Hooks run after the push: files a hook writes start the next run, which must
not find this commit still local.

## Locks

The pull run, the committer and `enable`/`disable` take a per-repo lock, in
`$XDG_RUNTIME_DIR/git-autosync/<repo>/`. The pull run skips its turn when the
lock is taken; the committer waits up to two minutes, then starts over.

## Notifications and problems

Successes ("Pulled 2 commit(s)", "Pushed 3 file(s)") notify every time.

A failure is a problem, keyed by what failed:

| Problem | Raised by |
|---|---|
| `settings` | a missing or invalid settings file |
| `repo-state` | a half-done rebase or merge, conflicts, or HEAD off the branch |
| `pull-blocked` | pull mode, when local edits or commits stop the fast-forward |
| `remote-unreachable` | the committer, on each failed attempt to reach the remote (`remote.connection-attempts`) and after the last |
| `add-failed`, `commit-failed`, `integrate-failed`, `push-failed` | the committer's steps |
| `hook-after-pull`, `hook-after-commit` | a hook exiting non-zero |

Each notification a problem sends repeats only once
`notifications.repeat-error-after` has passed, while the exact same message
keeps coming up. A different message notifies straight away. The problem is
resolved when the step it is about next succeeds, and everything it sent can
notify again. Open problems live in
`~/.local/state/git-autosync/<repo>/problems/<problem>/`, one file per message,
and `status` lists them.

