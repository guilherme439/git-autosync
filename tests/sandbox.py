"""A throwaway world for running git-autosync's scripts: a bare remote, clones
of it, and every place the scripts write (XDG dirs, HOME) inside one temp dir.
notify-send and systemctl are stubs that record their calls."""

import fcntl
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin" / "git-autosync"
LIB = ROOT / "lib"

NOTIFY_SEND_STUB = """#!/bin/bash
printf '%s\\n' "$*" >> "$SANDBOX/notifications.log"
"""

# Records each call. Answers the questions the scripts ask: units are
# installed, nothing is active, and the listed units come from a file.
SYSTEMCTL_STUB = """#!/bin/bash
printf '%s\\n' "$*" >> "$SANDBOX/systemctl.log"
case "$*" in
    *is-active*--quiet*|*--quiet*is-active*) exit 3 ;;
    *is-active*) echo inactive; exit 3 ;;
    *is-enabled*) exit 1 ;;
    *list-units*) cat "$SANDBOX/units.list" 2>/dev/null ;;
esac
exit 0
"""


class Sandbox:
    def __init__(self):
        self.path = Path(tempfile.mkdtemp(prefix="git-autosync-test-"))
        self.remote = self.path / "remote.git"
        self.env = self._environment()
        git("init", "-q", "--bare", "-b", "main", str(self.remote), env=self.env)
        self.write_global_config('[remote]\nconnection-retry-delay = "0s"\n')

    def _environment(self):
        stubs = self.path / "stubs"
        stubs.mkdir()
        for name, text in [("notify-send", NOTIFY_SEND_STUB), ("systemctl", SYSTEMCTL_STUB)]:
            stub = stubs / name
            stub.write_text(text)
            stub.chmod(0o755)
        home = self.path / "home"
        home.mkdir()
        return {
            **os.environ,
            "SANDBOX": str(self.path),
            "HOME": str(home),
            "PATH": f"{stubs}:{os.environ['PATH']}",
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_STATE_HOME": str(home / ".local" / "state"),
            "XDG_RUNTIME_DIR": str(self.path / "run"),
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
        }

    def remove(self):
        shutil.rmtree(self.path, ignore_errors=True)

    # ------------------------------------------------------------ repos --

    def clone(self, name, settings):
        """A clone with its own settings file, kept out of git so each clone
        can have its own. The first clone also pushes the first commit."""
        repo = self.path / name
        git("clone", "-q", str(self.remote), str(repo), env=self.env)
        with open(repo / ".git" / "info" / "exclude", "a") as exclude:
            exclude.write(".git-autosync.toml\n")
        self.write_settings(repo, settings)
        if not self.remote_log():
            (repo / "README").write_text("first\n")
            git("add", "-A", cwd=repo, env=self.env)
            git("commit", "-qm", "first", cwd=repo, env=self.env)
            git("push", "-q", "origin", "main", cwd=repo, env=self.env)
        return repo

    def write_settings(self, repo, settings):
        (repo / ".git-autosync.toml").write_text(settings)

    def commit_elsewhere(self, path, text, message="elsewhere"):
        """Pushes a commit from a clone of its own, as another machine would."""
        other = self.path / f"other-{time.monotonic_ns()}"
        git("clone", "-q", str(self.remote), str(other), env=self.env)
        (other / path).parent.mkdir(parents=True, exist_ok=True)
        (other / path).write_text(text)
        git("add", "-A", cwd=other, env=self.env)
        git("commit", "-qm", message, cwd=other, env=self.env)
        git("push", "-q", "origin", "main", cwd=other, env=self.env)
        return head(other)

    def remote_log(self):
        result = subprocess.run(["git", "--git-dir", str(self.remote), "log", "--format=%s"],
                                capture_output=True, text=True, env=self.env)
        return result.stdout.splitlines()

    def remote_head(self):
        return git("--git-dir", str(self.remote), "rev-parse", "main", env=self.env)

    # ------------------------------------------------------------ running --

    def run(self, *command, cwd=None):
        return subprocess.run([str(part) for part in command], capture_output=True, text=True,
                              env=self.env, cwd=cwd or self.path, timeout=120)

    def pull(self, repo):
        return self.run(LIB / "pull.sh", repo)

    def cli(self, *arguments, cwd=None):
        return self.run(BIN, *arguments, cwd=cwd)

    def start_committer(self, repo):
        """Runs the committer as the watcher does, without waiting for its
        background run, which keeps writing to the log. Returns that run's pid."""
        with open(self.path / "committer.log", "a") as log:
            subprocess.run([str(LIB / "commit-push.sh"), str(repo)], stdout=log, stderr=log,
                           env=self.env, cwd=self.path, timeout=30, check=True)
        return int((self.run_dir(repo) / "debounce.pid").read_text())

    def commit_and_wait(self, repo):
        """Runs the committer, and waits for its background run to finish."""
        pid = self.start_committer(repo)
        wait_until(lambda: not process_exists(pid), what="the committer's run")

    # ------------------------------------------------------------ state --

    def instance(self, repo):
        result = subprocess.run(["systemd-escape", "--path", str(repo.resolve())],
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()

    def run_dir(self, repo):
        return Path(self.env["XDG_RUNTIME_DIR"]) / "git-autosync" / self.instance(repo)

    def state_dir(self, repo):
        return Path(self.env["XDG_STATE_HOME"]) / "git-autosync" / self.instance(repo)

    def problems(self, repo):
        """{problem: [messages]} for every open problem."""
        folder = self.state_dir(repo) / "problems"
        if not folder.is_dir():
            return {}
        return {problem.name: sorted(marker.read_text().strip() for marker in problem.iterdir())
                for problem in folder.iterdir()}

    def backdate_problems(self, repo, seconds):
        for marker in (self.state_dir(repo) / "problems").rglob("*"):
            if marker.is_file():
                past = time.time() - seconds
                os.utime(marker, (past, past))

    def notifications(self):
        log = self.path / "notifications.log"
        return log.read_text().splitlines() if log.is_file() else []

    def clear_notifications(self):
        (self.path / "notifications.log").unlink(missing_ok=True)

    def systemctl_calls(self):
        log = self.path / "systemctl.log"
        return log.read_text().splitlines() if log.is_file() else []

    def write_global_config(self, text):
        path = Path(self.env["XDG_CONFIG_HOME"]) / "git-autosync" / "config.toml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def hook(self, name):
        """A hook command that records its name and commits, and the file it records to."""
        record = self.path / f"{name}.log"
        return f'echo "{name} $GIT_AUTOSYNC_BEFORE $GIT_AUTOSYNC_AFTER" >> {record}', record

    def lock_is_free(self, repo):
        with open(self.run_dir(repo) / "operation.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                return False


def git(*arguments, cwd=None, env=None):
    result = subprocess.run(["git", *arguments], cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(arguments)} failed: {result.stderr}")
    return result.stdout.strip()


def head(repo):
    return git("-C", str(repo), "rev-parse", "HEAD")


def process_exists(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def wait_until(condition, what, timeout=30):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out waiting for {what}")
        time.sleep(0.1)
