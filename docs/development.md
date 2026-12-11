# Development

## Tests

```bash
tests/run.py
```

Runs in about 20 seconds, and touches nothing outside a temporary folder:

| File | Covers |
|---|---|
| `tests/test_settings.py` | Reading both settings files, and `git-autosync config` |
| `tests/test_pull.py` | The pull run, against throwaway repos and a local bare remote |
| `tests/test_commit_push.py` | The committer, the same way |
| `tests/test_cli.py` | `enable`, `disable`, `status` and the usage |

`tests/sandbox.py` builds the throwaway world: the repos, the XDG folders and
`HOME`, and stand-ins for `notify-send` and `systemctl` that record their
calls.

```bash
tests/run.py --systemd
```

Also runs `tests/test_systemd.py`, which enables two throwaway repos with the
real units in your user session and checks an edit travels from one to the
other. Its notifications reach your desktop.

## Publishing

[Moving to an apt repository](apt-repository.md) covers packaging
git-autosync as a `.deb`, for later.
