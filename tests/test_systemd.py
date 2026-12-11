"""Level 3: the real units, in your systemd user session. Opt-in, through
`tests/run.py --systemd`: they start real units, and their notifications reach
your desktop."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sandbox import BIN, git, head, wait_until

ENABLED = os.environ.get("GIT_AUTOSYNC_SYSTEMD_TESTS") == "1"


def escaped(repo):
    return subprocess.run(["systemd-escape", "--path", str(repo)], capture_output=True,
                          text=True, check=True).stdout.strip()


@unittest.skipUnless(ENABLED, "starts real units: run tests/run.py --systemd")
class SystemdTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp(prefix="git-autosync-systemd-test-"))
        self.env = {**os.environ,
                    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}
        self.remote = self.path / "remote.git"
        git("init", "-q", "--bare", "-b", "main", str(self.remote), env=self.env)
        self.syncing = self.clone("syncing", 'mode = "sync"\ndebounce = "2s"\n', first_commit=True)
        self.pulling = self.clone("pulling", 'mode = "pull"\npull-interval = "1m"\n')
        self.addCleanup(self.clean_up)

    def clone(self, name, settings, first_commit=False):
        repo = self.path / name
        git("clone", "-q", str(self.remote), str(repo), env=self.env)
        with open(repo / ".git" / "info" / "exclude", "a") as exclude:
            exclude.write(".git-autosync.toml\n")
        (repo / ".git-autosync.toml").write_text(settings)
        if first_commit:
            (repo / "README").write_text("first\n")
            git("add", "-A", cwd=repo, env=self.env)
            git("commit", "-qm", "first", cwd=repo, env=self.env)
            git("push", "-q", "origin", "main", cwd=repo, env=self.env)
        return repo

    def autosync(self, *arguments):
        return subprocess.run([str(BIN), *arguments], capture_output=True, text=True, env=self.env)

    def clean_up(self):
        for repo in (self.syncing, self.pulling):
            self.autosync("disable", repo)
        shutil.rmtree(self.path, ignore_errors=True)

    def test_an_edit_reaches_the_other_clone(self):
        for repo in (self.syncing, self.pulling):
            result = self.autosync("enable", repo)
            self.assertEqual(0, result.returncode, result.stderr)

        watcher = f"git-autosync-watch@{escaped(self.syncing)}.service"
        wait_until(lambda: subprocess.run(["systemctl", "--user", "is-active", "--quiet", watcher]).returncode == 0,
                   what="the watcher to start")
        (self.syncing / "notes.txt").write_text("hello\n")
        remote_head = lambda: git("--git-dir", str(self.remote), "rev-parse", "main", env=self.env)
        wait_until(lambda: remote_head() == head(self.syncing) and len(git(
            "--git-dir", str(self.remote), "log", "--oneline", env=self.env).splitlines()) == 2,
            what="the edit to be pushed")

        subprocess.run(["systemctl", "--user", "start", f"git-autosync-pull@{escaped(self.pulling)}.service"],
                       check=True)
        self.assertEqual(remote_head(), head(self.pulling))
        self.assertEqual("hello\n", (self.pulling / "notes.txt").read_text())
