# git-autosync

**Your repos, synced across machines.** Edit on one, and git-autosync commits,
pushes, and pulls it into the others.

```
                commit + push                        pull
+-----------+                   +-----------+                   +-----------+
|   laptop  | ----------------> |   GitHub  | ----------------> |  desktop  |
+-----------+                   +-----------+                   +-----------+
```

- 🔁 **Two modes per repo**: `sync` commits and pushes your edits; `pull` only
  keeps the repo up to date.
- 🪝 **Hooks** after each pull or commit. Easy to setup.
- 🔔 **Desktop notifications** when something needs you, without repeating
  the same one all day.
- ⚙️ **One file** in each repo fully configures it.

## Quick start

Needs Linux with systemd, git, inotify-tools and python 3.11+.

```bash
git clone git@github.com:guilherme439/git-autosync.git
```

```bash
cd git-autosync && ./install.sh
```

Then, in any repo, add a `.git-autosync.toml` with the `mode` you want:

```bash
echo 'mode = "sync"' > .git-autosync.toml
```

...and run:

```bash
git-autosync enable
```

## Docs

- [Usage](docs/usage.md): commands, logs, uninstalling
- [Settings](docs/settings.md): per repo and global
- [How it works](docs/how-it-works.md)
