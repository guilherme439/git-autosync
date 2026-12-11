# Settings

Durations are a number followed by `s`, `m`, `h` or `d`: `"30s"`, `"5m"`,
`"1d"`.

## Per repo

In `.git-autosync.toml`, at the repo's root:

```toml
mode = "sync"
pull-interval = "5m"
debounce = "5m"
unwatched = ["node_modules", "*.log"]

[hooks]
after-pull = "scripts/after-pull.sh"
```

| Setting | Default | Meaning |
|---|---|---|
| `mode` | required | `pull` only pulls. `sync` also commits and pushes local edits |
| `branch` | `"main"` | The branch synced |
| `remote` | `"origin"` | The remote synced with |
| `pull-interval` | `"5m"` | How often it pulls |
| `debounce` | `"5m"` | How long edits must sit unchanged before they are committed |
| `unwatched` | `[]` | Names of files or folders whose edits don't start a commit, such as `["node_modules", "*.log"]`. They are still committed with the next edit that does. Instead of a list, it can be the path of a file in the repo with one name per line, where lines starting with `#` are skipped |
| `hooks.after-pull` | none | A command run after commits arrive from the remote |
| `hooks.after-commit` | none | A command run after the repo's edits are committed and pushed |

Hooks are shell commands, run from the repo root. The commits before and after
what they are about are in `$GIT_AUTOSYNC_BEFORE` and `$GIT_AUTOSYNC_AFTER`. When each one runs is in [how it works](how-it-works.md#the-committer-libwatchsh-libcommit-pushsh).

What `.gitignore` ignores never starts a commit, with no setting needed:
`unwatched` is for what git does track.

A changed settings file applies on the repo's next pull.

## For every repo

In `~/.config/git-autosync/config.toml`, optional. `git-autosync config` reads
and changes it the way `git config --global` does for git:

| Command | Does |
|---|---|
| `git-autosync config --list` | Shows every setting, and which are defaults |
| `git-autosync config <key>` | Shows one setting's value |
| `git-autosync config <key> <value>` | Sets it |
| `git-autosync config --unset <key>` | Puts it back to its default |
| `git-autosync config --edit` | Opens the file in `$VISUAL` or `$EDITOR`, starting it with every setting at its default when it doesn't exist yet |

The file looks like this:

```toml
[notifications]
repeat-error-after = "1d"

[remote]
connection-attempts = 3
connection-retry-delay = "10s"
```

| Setting | Default | Meaning |
|---|---|---|
| `notifications.repeat-error-after` | `"1d"` | How long an error or warning stays quiet before the exact same one notifies again |
| `remote.connection-attempts` | `3` | How many times a sync-mode repo tries to reach its remote before giving up on a push, until the next edit |
| `remote.connection-retry-delay` | `"10s"` | How long it waits between those attempts |
