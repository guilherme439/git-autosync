# Usage

## Syncing a repo

Add a `.git-autosync.toml` at the root of the repo, with at least its mode
([all the settings](settings.md)):

```toml
mode = "sync"
```

Then, in that repo:

```bash
git-autosync enable
```

## Commands

| Command | Does |
|---|---|
| `git-autosync enable [repo]` | Starts syncing the repo, as its settings say |
| `git-autosync disable [repo]` | Stops syncing it |
| `git-autosync status [repo]` | Shows how its syncing is doing, its open problems and its recent log |
| `git-autosync status --all` | Shows every synced repo |
| `git-autosync pull [repo]` | Pulls now, as the timer does |
| `git-autosync config ...` | Reads and changes the global settings, like `git config --global`: [settings](settings.md#for-every-repo) |

The repo defaults to the one in the current directory.

## Logs

```bash
journalctl --user -t git-autosync-pull -t git-autosync-watch -f
```

## Uninstall

In git-autosync's clone:

```bash
./uninstall.sh
```

It stops syncing every repo and removes the command, the units and
git-autosync's state. The repos and their settings files stay.
