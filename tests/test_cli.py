"""Level 2: the git-autosync command, with systemctl stubbed."""

import unittest

from sandbox import Sandbox, git


class CliTest(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox()
        self.addCleanup(self.sandbox.remove)

    def unit_dir(self):
        return self.sandbox.path / "home" / ".config" / "systemd" / "user"

    def drop_in(self, repo):
        return self.unit_dir() / f"git-autosync-pull@{self.sandbox.instance(repo)}.timer.d" / "interval.conf"

    def test_enable_in_pull_mode(self):
        repo = self.sandbox.clone("pull", 'mode = "pull"\npull-interval = "10m"\n')
        result = self.sandbox.cli("enable", cwd=repo)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("in pull mode", result.stdout)
        instance = self.sandbox.instance(repo)
        calls = self.sandbox.systemctl_calls()
        self.assertIn(f"--user -q enable git-autosync-pull@{instance}.timer", calls)
        self.assertIn(f"--user restart git-autosync-pull@{instance}.timer", calls)
        self.assertIn(f"--user -q disable --now git-autosync-watch@{instance}.service", calls)
        self.assertIn("OnUnitActiveSec=600s", self.drop_in(repo).read_text())

    def test_enable_in_sync_mode_starts_the_watcher(self):
        repo = self.sandbox.clone("sync", 'mode = "sync"\n')
        self.sandbox.cli("enable", repo)
        instance = self.sandbox.instance(repo)
        calls = self.sandbox.systemctl_calls()
        self.assertIn(f"--user -q enable git-autosync-watch@{instance}.service", calls)
        self.assertIn(f"--user restart git-autosync-watch@{instance}.service", calls)

    def test_enable_with_a_path_from_anywhere(self):
        repo = self.sandbox.clone("pull", 'mode = "pull"\n')
        result = self.sandbox.cli("enable", repo, cwd="/")
        self.assertEqual(0, result.returncode, result.stderr)

    def test_enable_refuses_without_settings_or_a_remote(self):
        repo = self.sandbox.clone("pull", 'mode = "pull"\n')
        (repo / ".git-autosync.toml").unlink()
        result = self.sandbox.cli("enable", repo)
        self.assertEqual(1, result.returncode)
        self.assertIn(".git-autosync.toml does not exist", result.stderr)

        self.sandbox.write_settings(repo, 'mode = "pull"\nremote = "upstream"\n')
        result = self.sandbox.cli("enable", repo)
        self.assertEqual(1, result.returncode)
        self.assertIn("has no remote called upstream", result.stderr)

    def test_disable_cleans_up(self):
        repo = self.sandbox.clone("pull", 'mode = "pull"\n')
        self.sandbox.cli("enable", repo)
        result = self.sandbox.cli("disable", repo)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(self.sandbox.state_dir(repo).exists())
        self.assertFalse(self.drop_in(repo).exists())

    def test_status_outside_a_synced_repo(self):
        result = self.sandbox.cli("status", cwd="/")
        self.assertIn("Not in a git repo. git-autosync status --all", result.stdout)
        repo = self.sandbox.clone("pull", 'mode = "pull"\n')
        result = self.sandbox.cli("status", cwd=repo)
        self.assertIn("isn't synced. git-autosync status --all", result.stdout)

    def test_status_of_a_synced_repo(self):
        repo = self.sandbox.clone("pull", 'mode = "pull"\n')
        self.sandbox.cli("enable", repo)
        git("checkout", "-q", "-b", "elsewhere", cwd=repo)
        self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        self.sandbox.pull(repo)
        result = self.sandbox.cli("status", repo)
        self.assertIn("mode       pull", result.stdout)
        self.assertIn("pulling    stopped", result.stdout)
        self.assertIn("repo-state: Not syncing: HEAD is on 'elsewhere'", result.stdout)

    def test_status_of_all(self):
        self.assertIn("No repo is synced.", self.sandbox.cli("status", "--all").stdout)
        repo = self.sandbox.clone("pull", 'mode = "pull"\n')
        units = self.sandbox.path / "units.list"
        units.write_text(f"git-autosync-pull@{self.sandbox.instance(repo)}.timer loaded active waiting x\n")
        result = self.sandbox.cli("status", "--all")
        self.assertIn(f"pull  {repo}", result.stdout)
        self.assertIn("mode       pull", result.stdout)

    def test_unknown_commands_show_the_usage(self):
        result = self.sandbox.cli("statsu")
        self.assertEqual(1, result.returncode)
        self.assertIn("unknown command 'statsu'", result.stderr)
        self.assertIn("usage: git-autosync <command> [repo]", result.stderr)

    def test_config(self):
        self.assertEqual(0, self.sandbox.cli("config", "remote.connection-attempts", "5").returncode)
        self.assertEqual("5\n", self.sandbox.cli("config", "remote.connection-attempts").stdout)
