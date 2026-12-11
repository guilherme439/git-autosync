"""Level 2: the pull run (lib/pull.sh), against real repos in a sandbox."""

import unittest

from sandbox import Sandbox, git, head


class PullTest(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox()
        self.addCleanup(self.sandbox.remove)
        self.hook, self.hook_record = self.sandbox.hook("after-pull")

    def clone(self, mode, extra=""):
        return self.sandbox.clone(mode, f'mode = "{mode}"\n{extra}\n[hooks]\nafter-pull = \'{self.hook}\'\n')

    def test_up_to_date_does_nothing(self):
        repo = self.clone("pull")
        result = self.sandbox.pull(repo)
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertEqual([], self.sandbox.notifications())
        self.assertFalse(self.hook_record.exists())

    def test_pulls_and_runs_the_hook_with_both_commits(self):
        repo = self.clone("pull")
        before = head(repo)
        after = self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        self.sandbox.pull(repo)
        self.assertEqual(after, head(repo))
        self.assertEqual(f"after-pull {before} {after}\n", self.hook_record.read_text())
        self.assertEqual(["-u normal -i emblem-default Git Autosync: pull Pulled 1 commit(s)"],
                         self.sandbox.notifications())

    def test_sync_mode_leaves_local_edits_to_the_committer(self):
        repo = self.clone("sync")
        (repo / "mine.txt").write_text("local\n")
        before = head(repo)
        self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        result = self.sandbox.pull(repo)
        self.assertEqual(before, head(repo))
        self.assertIn("leaving the pull to the committer", result.stdout)

    def test_pull_mode_pulls_over_unrelated_edits(self):
        repo = self.clone("pull")
        (repo / "README").write_text("edited here\n")
        after = self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        self.sandbox.pull(repo)
        self.assertEqual(after, head(repo))
        self.assertEqual("edited here\n", (repo / "README").read_text())

    def test_pull_mode_blocked_notifies_once_then_again_after_the_period(self):
        repo = self.clone("pull")
        (repo / "README").write_text("edited here\n")
        self.sandbox.commit_elsewhere("README", "edited there\n")
        blocked = "Git Autosync Error: pull Can't pull: local edits or commits are in the way - see git-autosync status"

        self.sandbox.pull(repo)
        self.sandbox.pull(repo)
        self.assertEqual([f"-u normal -i dialog-warning {blocked}"], self.sandbox.notifications())
        self.assertIn("pull-blocked", self.sandbox.problems(repo))

        self.sandbox.backdate_problems(repo, 2 * 86400)
        self.sandbox.pull(repo)
        self.assertEqual(2, len(self.sandbox.notifications()))

    def test_a_pull_that_succeeds_resolves_the_block(self):
        repo = self.clone("pull")
        (repo / "README").write_text("edited here\n")
        self.sandbox.commit_elsewhere("README", "edited there\n")
        self.sandbox.pull(repo)
        git("checkout", "README", cwd=repo)
        self.sandbox.pull(repo)
        self.assertEqual({}, self.sandbox.problems(repo))

    def test_refuses_a_checkout_mid_rebase_or_off_the_branch(self):
        repo = self.clone("pull")
        self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        git("checkout", "-q", "-b", "elsewhere", cwd=repo)
        before = head(repo)
        self.sandbox.pull(repo)
        self.assertEqual(before, head(repo))
        self.assertEqual(["Not syncing: HEAD is on 'elsewhere', not main - see git-autosync status"],
                         self.sandbox.problems(repo)["repo-state"])

    def test_an_unreachable_remote_stays_quiet(self):
        repo = self.clone("pull")
        git("remote", "set-url", "origin", str(self.sandbox.path / "missing.git"), cwd=repo)
        result = self.sandbox.pull(repo)
        self.assertEqual(0, result.returncode)
        self.assertIn("remote unreachable", result.stdout)
        self.assertEqual([], self.sandbox.notifications())

    def test_wrong_settings_notify(self):
        repo = self.clone("pull")
        self.sandbox.write_settings(repo, 'mode = "both"\n')
        result = self.sandbox.pull(repo)
        self.assertEqual(1, result.returncode)
        self.assertIn("settings", self.sandbox.problems(repo))
        self.assertEqual(1, len(self.sandbox.notifications()))

    def test_changed_settings_are_applied_to_the_units(self):
        repo = self.clone("pull")
        self.sandbox.cli("enable", repo)
        self.sandbox.write_settings(repo, 'mode = "sync"\npull-interval = "1h"\n')
        calls_before = len(self.sandbox.systemctl_calls())
        self.sandbox.pull(repo)
        calls = self.sandbox.systemctl_calls()[calls_before:]
        instance = self.sandbox.instance(repo)
        self.assertIn(f"--user restart git-autosync-watch@{instance}.service", calls)
        drop_in = (self.sandbox.path / "home/.config/systemd/user"
                   / f"git-autosync-pull@{instance}.timer.d/interval.conf")
        self.assertIn("OnUnitActiveSec=3600s", drop_in.read_text())

    def test_unchanged_settings_leave_the_units_alone(self):
        repo = self.clone("pull")
        self.sandbox.cli("enable", repo)
        calls_before = len(self.sandbox.systemctl_calls())
        self.sandbox.pull(repo)
        self.assertEqual([], [call for call in self.sandbox.systemctl_calls()[calls_before:]
                              if "restart" in call or "enable" in call])

    def test_hooks_come_from_the_settings_after_the_pull(self):
        repo = self.clone("pull")
        other_hook, other_record = self.sandbox.hook("other")
        self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        # Stands in for a pull that changes the settings: the run reads them again after it.
        self.sandbox.write_settings(repo, f'mode = "pull"\n[hooks]\nafter-pull = \'{other_hook}\'\n')
        self.sandbox.pull(repo)
        self.assertTrue(other_record.exists())
        self.assertFalse(self.hook_record.exists())

    def test_a_failing_hook_notifies(self):
        repo = self.sandbox.clone("pull", 'mode = "pull"\n[hooks]\nafter-pull = "exit 4"\n')
        self.sandbox.commit_elsewhere("notes.txt", "hello\n")
        self.sandbox.pull(repo)
        self.assertEqual(["The after-pull hook failed (exit 4) - see git-autosync status"],
                         self.sandbox.problems(repo)["hook-after-pull"])
