# Moving to an apt repository

git-autosync installs from a clone for now. This is how to publish it as a
`.deb` in a signed apt repository hosted on GitHub Pages, so it installs and
updates with `apt`.

## The package

One `Architecture: all` package covers every Ubuntu release. Build it in CI
with [nfpm](https://nfpm.goreleaser.com) or `dpkg-deb`:

| Path | Holds |
|---|---|
| `/usr/lib/git-autosync/` | `bin/` and `lib/` |
| `/usr/bin/git-autosync` | a link to `/usr/lib/git-autosync/bin/git-autosync` |
| `/usr/lib/systemd/user/` | the three units, with `{{BIN}}` replaced by `/usr/bin/git-autosync` at build time |

Depends: `git, inotify-tools, python3 (>= 3.11), systemd`. Recommends:
`libnotify-bin`.

Ship the units disabled: each repo enables its own instance. Leave out
`dh_installsystemduser`'s default enable, which turns units on for every user.

## The repository

1. Make a GPG key for signing, and store the private key as a CI secret.
2. On each release tag, a GitHub Actions workflow builds the `.deb`, adds it to
   the repository with `reprepro` (or `apt-ftparchive`), signs it, and
   publishes it to the `gh-pages` branch. Attach the `.deb` to the GitHub
   release too.
3. Publish the public key in the same Pages site.

GitHub Pages needs a public repo on a free plan, which this already is.
[git-syr](https://github.com/aceberg/git-syr) publishes this exact way, and is
a working example.

## On each machine, once

```bash
curl -fsSL https://guilherme439.github.io/git-autosync/key.gpg | sudo tee /etc/apt/keyrings/git-autosync.gpg >/dev/null
```

```bash
echo "deb [signed-by=/etc/apt/keyrings/git-autosync.gpg] https://guilherme439.github.io/git-autosync stable main" | sudo tee /etc/apt/sources.list.d/git-autosync.list
```

```bash
sudo apt update && sudo apt install git-autosync
```

Updates then arrive with `apt upgrade` and the Software Updater. For
unattended upgrades, add the repository's origin to
`Unattended-Upgrade::Origins-Pattern`.

## What changes in git-autosync

- `install.sh` and `uninstall.sh` go: the package does their job.
- Its own `.git-autosync.toml` goes: apt keeps it up to date.
- A running watcher keeps its old code until restarted. Pull runs pick up the
  new code straight away.
- Instances enabled from a clone point at the clone's `bin/`. Run `./uninstall.sh`
  in the clone before installing the package, then `git-autosync enable` again
  in each repo.
